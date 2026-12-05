"""Explicit enrollment for a pinned, model-backed sentence capability."""

from __future__ import annotations

import sys
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import files
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.core.semantic_ingestion.model_sentence_segmentation import SentenceSegmentationPolicy

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_MODEL_DOMAIN = b"memorii.semantic-ingestion.sentence-model-assets.v1"
_TOKENIZER_DOMAIN = b"memorii.semantic-ingestion.sentence-tokenizer-assets.v1"
_RUNTIME_DOMAIN = b"memorii.semantic-ingestion.sentence-model-runtime.v1"
_ADAPTER_DOMAIN = b"memorii.semantic-ingestion.sentence-model-adapter.v1"
_SELECTION_DOMAIN = b"memorii.semantic-ingestion.model-sentence-selection.v1"


class SentenceModelAsset(BaseModel):
    relative_path: str = Field(min_length=1, max_length=512)
    sha256: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _path(self) -> Self:
        path = PurePosixPath(self.relative_path)
        if path.is_absolute() or path.as_posix() != self.relative_path or any(part in {".", ".."} for part in path.parts):
            raise ValueError("sentence model asset path must be canonical and relative")
        return self


class SentenceRuntimeDependency(BaseModel):
    distribution: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    version: str = Field(min_length=1, max_length=128)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


def _assets_digest(domain: bytes, assets: tuple[SentenceModelAsset, ...]) -> str:
    return contract_digest(domain, tuple(item.model_dump(mode="python") for item in assets))


def _runtime_digest(python_version: str, dependencies: tuple[SentenceRuntimeDependency, ...]) -> str:
    return contract_digest(_RUNTIME_DOMAIN, {
        "python_version": python_version,
        "dependencies": tuple(item.model_dump(mode="python") for item in dependencies),
    })


def sentence_model_adapter_digest() -> str:
    root = files("memorii.core")
    paths = (
        "semantic_ingestion/model_sentence_segmentation.py", "semantic_ingestion/model_sentence_profile.py",
        "semantic_ingestion/model_sentence_request.py", "semantic_ingestion/sat_sentence_model.py",
        "semantic_ingestion/model_prepared_source.py", "semantic_ingestion/model_source_preparation.py",
        "semantic_ingestion/model_materialization_contracts.py", "semantic_ingestion/model_graph_authority.py",
        "semantic_ingestion/source_preparation.py", "semantic_ingestion/current_bootstrap_v3_materializer.py",
        "semantic_ingestion/current_bootstrap_v3_dynamic_authority.py", "semantic_ingestion/current_bootstrap_v3_authority.py",
        "semantic_ingestion/source_normalization_execution.py", "semantic_ingestion/source_normalization_stage.py",
        "semantic_ingestion/linguistic_adapters.py", "semantic_ingestion/stanza_source_proposals.py",
        "semantic_ingestion/source_literal_v3_lanes.py", "semantic_ingestion/bootstrap_graph_builtin.py",
        "semantic_ingestion/bootstrap_graph_repository.py", "memory_evolution/atomic_store.py",
        "memory_evolution/writer_admission.py", "provider/ingestion.py",
    )
    components = {name: sha256(root.joinpath(name).read_bytes()).hexdigest() for name in paths}
    integrations = files("memorii.integrations")
    for name in ("hermes_factory.py", "hermes_local_authority.py"):
        components[f"integrations/{name}"] = sha256(integrations.joinpath(name).read_bytes()).hexdigest()
    return contract_digest(_ADAPTER_DOMAIN, components)


class ModelSentenceSelection(BaseModel):
    """One optional segmentation capability bound to an open-profile selection."""

    schema_id: Literal["memorii.semantic_ingestion.model_sentence_selection"]
    schema_version: Literal[1]
    base_selection_digest: _Digest
    model_directory: str = Field(min_length=1, max_length=512)
    tokenizer_directory: str = Field(min_length=1, max_length=512)
    model_assets: tuple[SentenceModelAsset, ...] = Field(min_length=1)
    tokenizer_assets: tuple[SentenceModelAsset, ...] = Field(min_length=1)
    python_version: str = Field(pattern=r"^[0-9]+\.[0-9]+$")
    runtime_dependencies: tuple[SentenceRuntimeDependency, ...] = Field(min_length=1)
    policy: SentenceSegmentationPolicy
    selection_digest: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def _validate_selection(self) -> Self:
        for directory in (self.model_directory, self.tokenizer_directory):
            path = PurePosixPath(directory)
            if path.is_absolute() or path.as_posix() != directory or any(part in {".", ".."} for part in path.parts):
                raise ValueError("sentence model directory must be canonical and relative")
        for directory, assets in ((self.model_directory, self.model_assets),
                                  (self.tokenizer_directory, self.tokenizer_assets)):
            paths = tuple(asset.relative_path for asset in assets)
            if paths != tuple(sorted(set(paths))) or any(not path.startswith(directory + "/") for path in paths):
                raise ValueError("sentence model assets must be unique, sorted and inside their directory")
        dependencies = tuple(item.distribution for item in self.runtime_dependencies)
        required = {"huggingface-hub", "numpy", "safetensors", "tokenizers", "torch", "transformers", "wtpsplit"}
        if dependencies != tuple(sorted(set(dependencies))) or not required.issubset(dependencies):
            raise ValueError("sentence runtime dependencies must be unique, sorted and complete")
        if (
            f"{self.model_directory}/config.json" not in {item.relative_path for item in self.model_assets}
            or f"{self.model_directory}/model.safetensors" not in {item.relative_path for item in self.model_assets}
            or f"{self.tokenizer_directory}/tokenizer.json" not in {item.relative_path for item in self.tokenizer_assets}
            or f"{self.tokenizer_directory}/tokenizer_config.json" not in {item.relative_path for item in self.tokenizer_assets}
        ):
            raise ValueError("sentence model or tokenizer inventory lacks required files")
        if (
            self.policy.model_digest != _assets_digest(_MODEL_DOMAIN, self.model_assets)
            or self.policy.tokenizer_digest != _assets_digest(_TOKENIZER_DOMAIN, self.tokenizer_assets)
            or self.policy.runtime_digest != _runtime_digest(self.python_version, self.runtime_dependencies)
        ):
            raise ValueError("sentence segmentation policy does not bind the selected model and runtime")
        body = self.model_dump(mode="python", exclude={"selection_digest"})
        if self.selection_digest != contract_digest(_SELECTION_DOMAIN, body):
            raise ValueError("sentence segmentation selection digest mismatch")
        return self

    @classmethod
    def issue(
        cls, *, base_selection_digest: str, model_directory: str, tokenizer_directory: str,
        model_assets: tuple[SentenceModelAsset, ...], tokenizer_assets: tuple[SentenceModelAsset, ...],
        python_version: str, runtime_dependencies: tuple[SentenceRuntimeDependency, ...],
        split_threshold_ppm: int, uncertainty_floor_ppm: int, max_parent_characters: int,
        max_sentence_characters: int,
    ) -> Self:
        policy = SentenceSegmentationPolicy.create(
            model_digest=_assets_digest(_MODEL_DOMAIN, model_assets),
            tokenizer_digest=_assets_digest(_TOKENIZER_DOMAIN, tokenizer_assets),
            runtime_digest=_runtime_digest(python_version, runtime_dependencies),
            adapter_digest=sentence_model_adapter_digest(),
            split_threshold_ppm=split_threshold_ppm, uncertainty_floor_ppm=uncertainty_floor_ppm,
            max_parent_characters=max_parent_characters, max_sentence_characters=max_sentence_characters,
        )
        body = {
            "schema_id": "memorii.semantic_ingestion.model_sentence_selection", "schema_version": 1,
            "base_selection_digest": base_selection_digest, "model_directory": model_directory,
            "tokenizer_directory": tokenizer_directory,
            "model_assets": tuple(item.model_dump(mode="python") for item in model_assets),
            "tokenizer_assets": tuple(item.model_dump(mode="python") for item in tokenizer_assets),
            "python_version": python_version,
            "runtime_dependencies": tuple(item.model_dump(mode="python") for item in runtime_dependencies),
            "policy": policy.model_dump(mode="python"),
        }
        return cls.model_validate({**body, "selection_digest": contract_digest(_SELECTION_DOMAIN, body)})

    def verify_inputs(self, *, base_selection_digest: str, asset_root: Path) -> None:
        """Verify the selection, installed runtime and every declared asset."""
        selected = type(self).model_validate(self.model_dump(mode="python"))
        if selected.base_selection_digest != base_selection_digest:
            raise ValueError("sentence selection does not bind the selected open profile")
        if selected.policy.adapter_digest != sentence_model_adapter_digest():
            raise ValueError("sentence segmentation adapter changed after selection")
        if selected.python_version != f"{sys.version_info.major}.{sys.version_info.minor}":
            raise ValueError("sentence segmentation Python version differs")
        for dependency in selected.runtime_dependencies:
            try:
                actual = version(dependency.distribution)
            except PackageNotFoundError as error:
                raise ValueError("sentence segmentation dependency is unavailable") from error
            if actual != dependency.version:
                raise ValueError("sentence segmentation dependency version differs")
        root = asset_root.resolve(strict=True)
        for directory, assets in ((selected.model_directory, selected.model_assets),
                                  (selected.tokenizer_directory, selected.tokenizer_assets)):
            path = root.joinpath(directory)
            if path.is_symlink() or not path.is_dir() or root not in path.resolve(strict=True).parents:
                raise ValueError("sentence segmentation asset directory is unavailable")
            actual_files = set()
            for item in path.rglob("*"):
                if item.is_symlink():
                    raise ValueError("sentence segmentation asset inventory contains a symlink")
                if item.is_file():
                    actual_files.add(item.relative_to(root).as_posix())
            if actual_files != {item.relative_path for item in assets}:
                raise ValueError("sentence segmentation asset inventory differs")
        for asset in (*selected.model_assets, *selected.tokenizer_assets):
            unresolved = root.joinpath(asset.relative_path)
            if unresolved.is_symlink() or not unresolved.is_file():
                raise ValueError("sentence segmentation asset is unavailable")
            path = unresolved.resolve(strict=True)
            if root not in path.parents:
                raise ValueError("sentence segmentation asset leaves its root")
            digest = sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != asset.sha256:
                raise ValueError("sentence segmentation asset digest differs")

    def authorizes_policy(self, policy: SentenceSegmentationPolicy, *, base_selection_digest: str, asset_root: Path) -> bool:
        """Fail closed unless the currently selected policy and assets match."""
        try:
            self.verify_inputs(base_selection_digest=base_selection_digest, asset_root=asset_root)
            return SentenceSegmentationPolicy.model_validate(policy.model_dump(mode="python")) == self.policy
        except (OSError, TypeError, ValueError):
            return False

"""Versioned selection for the not-yet-activated open graph extraction path.

The selection binds configuration, source code and local language assets.  It
is not a semantic qualification, and cannot authorize a graph write.
"""

from __future__ import annotations

import json
from hashlib import sha256
from importlib.resources import files
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.core.semantic_ingestion.linguistic_adapters import AnalyzerAssetManifest, verify_local_assets
from memorii.core.semantic_ingestion.open_graph_proposals import OPEN_GRAPH_OUTPUT_SCHEMA, OPEN_GRAPH_PROMPT

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_SELECTION_DOMAIN = b"memorii.semantic-ingestion.open-luna-stanza-selection.v1"
_COMPONENT_DOMAIN = b"memorii.semantic-ingestion.open-luna-stanza-components.v1"
_CODE_FILES = (
    "memory_evolution/stanza_native_syntax.py",
    "semantic_ingestion/open_graph_proposals.py",
    "semantic_ingestion/luna_project_assertion_transport.py",
    "semantic_ingestion/stanza_source_proposals.py",
)


def open_graph_component_fingerprint() -> str:
    root = files("memorii.core")
    return contract_digest(_COMPONENT_DOMAIN, {
        path: sha256(root.joinpath(path).read_bytes()).hexdigest() for path in _CODE_FILES
    })


def open_graph_prompt_digest() -> str:
    return sha256(OPEN_GRAPH_PROMPT.encode("utf-8")).hexdigest()


def open_graph_schema_digest() -> str:
    data = json.dumps(OPEN_GRAPH_OUTPUT_SCHEMA, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return sha256(data).hexdigest()


class OpenGraphAsset(BaseModel):
    relative_path: str = Field(min_length=1, max_length=512)
    sha256: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _relative_path(self) -> Self:
        path = PurePosixPath(self.relative_path)
        if path.is_absolute() or path.as_posix() != self.relative_path or any(part in {".", ".."} for part in path.parts):
            raise ValueError("language pack asset path must be canonical and relative")
        return self


class OpenGraphStanzaPack(BaseModel):
    """Caller-selected Stanza asset inventory; language tags are data."""

    language: str = Field(pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
    analyzer_id: str = Field(min_length=1, max_length=128)
    library_version: str = Field(min_length=1, max_length=64)
    adapter_version: str = Field(min_length=1, max_length=64)
    distribution_wheel_sha256: _Digest
    processors: tuple[str, ...] = Field(min_length=1, max_length=16)
    assets: tuple[OpenGraphAsset, ...] = Field(min_length=1, max_length=64)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _canonical_pack(self) -> Self:
        if not {"tokenize", "pos", "lemma", "depparse", "ner"}.issubset(self.processors):
            raise ValueError("Stanza pack lacks required processors")
        if len(set(self.processors)) != len(self.processors):
            raise ValueError("Stanza pack processors must be unique")
        paths = tuple(item.relative_path for item in self.assets)
        if paths != tuple(sorted(set(paths))):
            raise ValueError("Stanza pack asset paths must be unique and sorted")
        return self

    def manifest(self) -> AnalyzerAssetManifest:
        return AnalyzerAssetManifest(
            analyzer_id=self.analyzer_id, analyzer_kind="stanza", library_version=self.library_version,
            adapter_version=self.adapter_version, supported_languages=(self.language,),
            processor_configuration=self.processors,
            files=tuple((item.relative_path, item.sha256) for item in self.assets),
            distribution_wheel_sha256=self.distribution_wheel_sha256,
        )


def stanza_only_component_fingerprint() -> str:
    """Bind the selected candidate route to its installed implementation."""
    from memorii.core.semantic_ingestion.stanza_luna_fewshot import LUNA_GRAPH_EXAMPLE_ASSETS

    root = files("memorii.core")
    paths = (
        "memory_evolution/atomic_store.py",
        "memory_evolution/stanza_native_syntax.py",
        "memory_evolution/writer_admission.py",
        "provider/factory.py",
        "provider/ingestion.py",
        "provider/service.py",
        "semantic_ingestion/hermes_completed_turn_runtime.py",
        "semantic_ingestion/source_language_detection.py",
        "semantic_ingestion/linguistic_adapters.py",
        "semantic_ingestion/luna_recovery_dispatch.py",
        "semantic_ingestion/luna_stanza_recovery.py",
        "semantic_ingestion/relational_noun_candidates.py",
        "semantic_ingestion/stanza_candidate_extraction.py",
        "semantic_ingestion/stanza_candidate_relations.py",
        "semantic_ingestion/stanza_graph_candidates.py",
        "semantic_ingestion/stanza_only_capture.py",
        "semantic_ingestion/stanza_luna_fewshot.py",
        "semantic_ingestion/stanza_luna_fewshot_adapter.py",
        "semantic_ingestion/stanza_only_candidate.py",
        "semantic_ingestion/stanza_only_execution.py",
        "semantic_ingestion/stanza_only_graph.py",
        "semantic_ingestion/stanza_only_luna_transport.py",
        "semantic_ingestion/stanza_only_publication.py",
        "semantic_ingestion/stanza_only_read.py",
        "semantic_ingestion/stanza_only_runtime.py",
        "semantic_ingestion/stanza_only_store.py",
    )
    components = {
        path: sha256(root.joinpath(path).read_bytes()).hexdigest() for path in paths
    }
    for asset, _ in LUNA_GRAPH_EXAMPLE_ASSETS:
        path = f"semantic_ingestion/{asset}"
        components[path] = sha256(root.joinpath(path).read_bytes()).hexdigest()
    lexemes = root.joinpath("semantic_ingestion/resources/stanza_candidate_lexemes.v1.json").read_bytes()
    components["semantic_ingestion/resources/stanza_candidate_lexemes.v1.json"] = sha256(lexemes).hexdigest()
    graph_lexicon = root.joinpath("semantic_ingestion/resources/stanza_graph_lexicon.v1.json").read_bytes()
    components["semantic_ingestion/resources/stanza_graph_lexicon.v1.json"] = sha256(graph_lexicon).hexdigest()
    integrations = files("memorii.integrations")
    for name in ("hermes_factory.py", "hermes_local_authority.py", "open_graph_setup.py"):
        components[f"integrations/{name}"] = sha256(integrations.joinpath(name).read_bytes()).hexdigest()
    return contract_digest(b"memorii.semantic-ingestion.stanza-only-components.v1", components)


def stanza_only_prompt_digest() -> str:
    from memorii.core.semantic_ingestion.stanza_luna_fewshot import luna_graph_contract

    return luna_graph_contract().registration_digest


def stanza_only_schema_digest() -> str:
    from memorii.core.semantic_ingestion.stanza_luna_fewshot import LUNA_GRAPH_SCHEMA

    data = json.dumps(LUNA_GRAPH_SCHEMA, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return sha256(data).hexdigest()


class StanzaOnlyProfileSelectionV1(BaseModel):
    """An installed, operator-selected candidate profile; it grants no graph authority."""

    schema_id: Literal["memorii.hermes.stanza_only_selection"] = "memorii.hermes.stanza_only_selection"
    schema_version: Literal[1] = 1
    installation_id: _Digest
    bootstrap_sidecar_digest: _Digest
    model: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}$")
    model_release_sha256: _Digest
    prompt_digest: _Digest
    output_schema_digest: _Digest
    component_fingerprint: _Digest
    language_model: OpenGraphAsset
    language_runtime_version: str = Field(min_length=1, max_length=64)
    minimum_probability_ppm: int = Field(ge=0, le=1_000_000)
    minimum_margin_ppm: int = Field(ge=0, le=1_000_000)
    stanza_packs: tuple[OpenGraphStanzaPack, ...] = Field(min_length=1, max_length=128)
    selection_digest: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _verify(self) -> Self:
        languages = tuple(pack.language for pack in self.stanza_packs)
        if languages != tuple(sorted(set(languages))) or self.model_release_sha256 == "0" * 64:
            raise ValueError("Stanza-only languages or model identity are invalid")
        if self.selection_digest != contract_digest(
            b"memorii.semantic-ingestion.stanza-only-selection.v1",
            self.model_dump(mode="python", exclude={"selection_digest"}),
        ):
            raise ValueError("Stanza-only selection digest is invalid")
        return self

    @classmethod
    def issue(cls, *, installation_id: str, bootstrap_sidecar_digest: str, model: str,
              model_release_sha256: str, language_model: OpenGraphAsset, language_runtime_version: str,
              minimum_probability_ppm: int, minimum_margin_ppm: int,
              stanza_packs: tuple[OpenGraphStanzaPack, ...]) -> Self:
        body = {
            "schema_id": "memorii.hermes.stanza_only_selection", "schema_version": 1,
            "installation_id": installation_id, "bootstrap_sidecar_digest": bootstrap_sidecar_digest,
            "model": model, "model_release_sha256": model_release_sha256,
            "prompt_digest": stanza_only_prompt_digest(), "output_schema_digest": stanza_only_schema_digest(),
            "component_fingerprint": stanza_only_component_fingerprint(),
            "language_model": language_model.model_dump(mode="python"),
            "language_runtime_version": language_runtime_version,
            "minimum_probability_ppm": minimum_probability_ppm, "minimum_margin_ppm": minimum_margin_ppm,
            "stanza_packs": tuple(pack.model_dump(mode="python") for pack in stanza_packs),
        }
        return cls.model_validate({**body, "selection_digest": contract_digest(
            b"memorii.semantic-ingestion.stanza-only-selection.v1", body,
        )})

    def verify_inputs(self, *, installation_id: str, bootstrap_sidecar_digest: str, asset_root: Path) -> None:
        if (self.installation_id, self.bootstrap_sidecar_digest) != (installation_id, bootstrap_sidecar_digest):
            raise ValueError("Stanza-only selection does not bind the installation")
        if (self.prompt_digest, self.output_schema_digest, self.component_fingerprint) != (
            stanza_only_prompt_digest(), stanza_only_schema_digest(), stanza_only_component_fingerprint(),
        ):
            raise ValueError("Stanza-only selection does not bind installed components")
        if asset_root.is_symlink():
            raise ValueError("Stanza-only asset root cannot be a symbolic link")
        root = asset_root.resolve(strict=True)
        model = asset_root / self.language_model.relative_path
        if (model.is_symlink() or not model.is_file() or root not in model.resolve(strict=True).parents
                or sha256(model.read_bytes()).hexdigest() != self.language_model.sha256):
            raise ValueError("language detector model does not match selection")
        for pack in self.stanza_packs:
            verify_local_assets(manifest=pack.manifest(), asset_root=asset_root)


class OpenGraphProfileSelection(BaseModel):
    """An explicit local selection, distinct from an active semantic capability."""

    schema_id: Literal["memorii.hermes.open_luna_stanza_selection"]
    schema_version: Literal[1]
    installation_id: _Digest
    bootstrap_sidecar_digest: _Digest
    model: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}$")
    model_release_sha256: _Digest
    prompt_digest: _Digest
    output_schema_digest: _Digest
    component_fingerprint: _Digest
    qualifier_fingerprint: _Digest | None
    language_packs: tuple[OpenGraphStanzaPack, ...] = Field(min_length=1, max_length=128)
    selection_digest: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _verify_selection(self) -> Self:
        languages = tuple(pack.language for pack in self.language_packs)
        if languages != tuple(sorted(set(languages))):
            raise ValueError("language pack tags must be unique and sorted")
        if self.selection_digest != contract_digest(
            _SELECTION_DOMAIN, self.model_dump(mode="python", exclude={"selection_digest"})
        ):
            raise ValueError("open graph profile selection digest is invalid")
        return self

    @classmethod
    def issue(
        cls, *, installation_id: str, bootstrap_sidecar_digest: str, model: str,
        model_release_sha256: str, language_packs: tuple[OpenGraphStanzaPack, ...],
    ) -> Self:
        body = {
            "schema_id": "memorii.hermes.open_luna_stanza_selection", "schema_version": 1,
            "installation_id": installation_id, "bootstrap_sidecar_digest": bootstrap_sidecar_digest,
            "model": model, "model_release_sha256": model_release_sha256,
            "prompt_digest": open_graph_prompt_digest(), "output_schema_digest": open_graph_schema_digest(),
            "component_fingerprint": open_graph_component_fingerprint(), "qualifier_fingerprint": None,
            "language_packs": tuple(pack.model_dump(mode="python") for pack in language_packs),
        }
        return cls.model_validate({**body, "selection_digest": contract_digest(_SELECTION_DOMAIN, body)})

    def verify_inputs(self, *, installation_id: str, bootstrap_sidecar_digest: str, asset_root: Path) -> None:
        if (self.installation_id, self.bootstrap_sidecar_digest) != (installation_id, bootstrap_sidecar_digest):
            raise ValueError("open graph selection does not bind current installation")
        if (self.prompt_digest, self.output_schema_digest, self.component_fingerprint) != (
            open_graph_prompt_digest(), open_graph_schema_digest(), open_graph_component_fingerprint()
        ):
            raise ValueError("open graph selection does not bind installed components")
        if asset_root.is_symlink():
            raise ValueError("open graph language pack root cannot be a symbolic link")
        for pack in self.language_packs:
            verify_local_assets(manifest=pack.manifest(), asset_root=asset_root)


class OpenGraphQualifierUnavailable(ValueError):
    """The selected capability cannot publish without independent qualification."""


def require_open_graph_qualifier(selection: OpenGraphProfileSelection) -> None:
    """Reject until an actual source-semantic qualifier is installed and bound."""
    # No source-semantic qualifier is implemented in this release. A hash or
    # locally generated source proposal alone is not a registered verifier.
    del selection
    raise OpenGraphQualifierUnavailable("open graph independent semantic qualifier is unavailable")


class OpenGraphStructurePolicy(BaseModel):
    """Parser-specific structural labels enrolled as language-pack data."""

    subject_dependencies: tuple[str, ...] = Field(min_length=1)
    object_dependencies: tuple[str, ...] = Field(min_length=1)
    argument_dependencies: tuple[str, ...]
    terminal_punctuation: tuple[str, ...]
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _canonical(self) -> Self:
        for values in (self.subject_dependencies, self.object_dependencies, self.argument_dependencies,
                       self.terminal_punctuation):
            if values != tuple(sorted(set(values))):
                raise ValueError("structure policy values must be unique and sorted")
        self.policy()
        return self

    def policy(self):
        from memorii.core.semantic_ingestion.source_literal_clause_analysis import LiteralStructurePolicy

        return LiteralStructurePolicy(
            subject_dependencies=frozenset(self.subject_dependencies), object_dependencies=frozenset(self.object_dependencies),
            argument_dependencies=frozenset(self.argument_dependencies), terminal_punctuation=frozenset(self.terminal_punctuation),
        )


class OpenGraphSpacyPack(BaseModel):
    """Independently supplied spaCy assets; the language and model are data."""

    language: str = Field(pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
    analyzer_id: str = Field(min_length=1, max_length=128)
    library_version: str = Field(min_length=1, max_length=64)
    adapter_version: str = Field(min_length=1, max_length=64)
    distribution_wheel_sha256: _Digest
    processors: tuple[str, ...] = Field(min_length=1, max_length=32)
    assets: tuple[OpenGraphAsset, ...] = Field(min_length=1)
    model_path: str = Field(min_length=1, max_length=512)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _canonical(self) -> Self:
        path = PurePosixPath(self.model_path)
        paths = tuple(item.relative_path for item in self.assets)
        if (path.is_absolute() or path.as_posix() != self.model_path or ".." in path.parts
                or paths != tuple(sorted(set(paths))) or len(set(self.processors)) != len(self.processors)):
            raise ValueError("spaCy pack paths and processors must be canonical")
        return self

    def manifest(self) -> AnalyzerAssetManifest:
        return AnalyzerAssetManifest(
            analyzer_id=self.analyzer_id, analyzer_kind="spacy", library_version=self.library_version,
            adapter_version=self.adapter_version, supported_languages=(self.language,),
            processor_configuration=self.processors,
            files=tuple((item.relative_path, item.sha256) for item in self.assets),
            distribution_wheel_sha256=self.distribution_wheel_sha256,
        )


class OpenGraphLanguagePair(BaseModel):
    language: str = Field(pattern=r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
    stanza: OpenGraphStanzaPack
    spacy: OpenGraphSpacyPack
    stanza_structure: OpenGraphStructurePolicy
    spacy_structure: OpenGraphStructurePolicy
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _independent_pair(self) -> Self:
        if (self.stanza.language != self.language or self.spacy.language != self.language
                or self.stanza.analyzer_id == self.spacy.analyzer_id
                or self.stanza.manifest().contract().analyzer_fingerprint == self.spacy.manifest().contract().analyzer_fingerprint):
            raise ValueError("language pack pair must contain two distinct analyzers for the selected language")
        return self


def open_graph_component_fingerprint_v2() -> str:
    root = files("memorii.core")
    selected = (*_CODE_FILES, "semantic_ingestion/source_language_detection.py",
                "semantic_ingestion/detected_source_contracts.py", "semantic_ingestion/detected_materialization_contracts.py",
                "semantic_ingestion/detected_luna_stanza_recovery.py", "semantic_ingestion/detected_stanza_qualification.py",
                "semantic_ingestion/luna_recovery_dispatch.py", "semantic_ingestion/luna_stanza_recovery.py",
                "semantic_ingestion/bootstrap_v3_proposal.py", "semantic_ingestion/bootstrap_v3_member_identity.py",
                "semantic_ingestion/bootstrap_v3_interpreter.py", "semantic_ingestion/bootstrap_graph_builtin.py",
                "semantic_ingestion/source_preparation.py", "semantic_ingestion/current_bootstrap_v3_materializer.py",
                "semantic_ingestion/current_bootstrap_v3_dynamic_authority.py", "semantic_ingestion/current_bootstrap_v3_authority.py",
                "semantic_ingestion/capability.py",
                "semantic_ingestion/source_literal_v3_lanes.py", "semantic_ingestion/source_analysis_phase.py",
                "semantic_ingestion/current_authority_evaluation.py",
                "semantic_ingestion/source_literal_clause_analysis.py",
                "semantic_ingestion/source_literal_qualification.py", "semantic_ingestion/source_attributed_open_arbitration.py",
                "semantic_ingestion/source_normalization_stage.py", "memory_evolution/source_attributed_open_policy.py",
                "semantic_ingestion/source_normalization_execution.py", "semantic_ingestion/source_normalization_authority.py",
                "memory_evolution/bootstrap_graph_planning.py", "memory_evolution/writer_admission.py",
                "memory_evolution/atomic_store.py", "provider/ingestion.py")
    components = {path: sha256(root.joinpath(path).read_bytes()).hexdigest() for path in selected}
    integrations = files("memorii.integrations")
    for name in ("hermes_factory.py", "hermes_local_authority.py"):
        components[f"integrations/{name}"] = sha256(integrations.joinpath(name).read_bytes()).hexdigest()
    return contract_digest(b"memorii.semantic-ingestion.open-luna-stanza-components.v2", components)


class OpenGraphProfileSelectionV2(BaseModel):
    """Configuration for a future detector- and dual-analyzer-bound route."""

    schema_id: Literal["memorii.hermes.open_luna_stanza_selection"] = "memorii.hermes.open_luna_stanza_selection"
    schema_version: Literal[2] = 2
    installation_id: _Digest
    bootstrap_sidecar_digest: _Digest
    model: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}$")
    model_release_sha256: _Digest
    prompt_digest: _Digest
    output_schema_digest: _Digest
    component_fingerprint: _Digest
    language_model: OpenGraphAsset
    language_runtime_version: str = Field(min_length=1, max_length=64)
    minimum_probability_ppm: int = Field(ge=0, le=1_000_000)
    minimum_margin_ppm: int = Field(ge=0, le=1_000_000)
    language_pairs: tuple[OpenGraphLanguagePair, ...] = Field(min_length=1, max_length=128)
    selection_digest: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _verify(self) -> Self:
        languages = tuple(pair.language for pair in self.language_pairs)
        if languages != tuple(sorted(set(languages))):
            raise ValueError("language pairs must be unique and sorted")
        if self.selection_digest != contract_digest(
            b"memorii.semantic-ingestion.open-luna-stanza-selection.v2",
            self.model_dump(mode="python", exclude={"selection_digest"}),
        ):
            raise ValueError("V2 selection digest is invalid")
        return self

    @classmethod
    def issue(
        cls, *, installation_id: str, bootstrap_sidecar_digest: str, model: str, model_release_sha256: str,
        language_model: OpenGraphAsset, language_runtime_version: str, minimum_probability_ppm: int,
        minimum_margin_ppm: int, language_pairs: tuple[OpenGraphLanguagePair, ...],
    ) -> Self:
        body = {
            "schema_id": "memorii.hermes.open_luna_stanza_selection", "schema_version": 2,
            "installation_id": installation_id, "bootstrap_sidecar_digest": bootstrap_sidecar_digest,
            "model": model, "model_release_sha256": model_release_sha256,
            "prompt_digest": open_graph_prompt_digest(), "output_schema_digest": open_graph_schema_digest(),
            "component_fingerprint": open_graph_component_fingerprint_v2(),
            "language_model": language_model.model_dump(mode="python"), "language_runtime_version": language_runtime_version,
            "minimum_probability_ppm": minimum_probability_ppm, "minimum_margin_ppm": minimum_margin_ppm,
            "language_pairs": tuple(pair.model_dump(mode="python") for pair in language_pairs),
        }
        return cls.model_validate({**body, "selection_digest": contract_digest(
            b"memorii.semantic-ingestion.open-luna-stanza-selection.v2", body,
        )})

    def verify_inputs(self, *, installation_id: str, bootstrap_sidecar_digest: str, asset_root: Path) -> None:
        if (self.installation_id, self.bootstrap_sidecar_digest) != (installation_id, bootstrap_sidecar_digest):
            raise ValueError("open graph selection does not bind current installation")
        if (self.prompt_digest, self.output_schema_digest, self.component_fingerprint) != (
            open_graph_prompt_digest(), open_graph_schema_digest(), open_graph_component_fingerprint_v2(),
        ):
            raise ValueError("open graph selection does not bind installed components")
        if asset_root.is_symlink():
            raise ValueError("open graph language pack root cannot be a symbolic link")
        model = asset_root.joinpath(self.language_model.relative_path)
        root = asset_root.resolve(strict=True)
        if (model.is_symlink() or not model.is_file() or root not in model.resolve(strict=True).parents
                or sha256(model.read_bytes()).hexdigest() != self.language_model.sha256):
            raise ValueError("language detector model does not match selection")
        for pair in self.language_pairs:
            verify_local_assets(manifest=pair.stanza.manifest(), asset_root=asset_root)
            verify_local_assets(manifest=pair.spacy.manifest(), asset_root=asset_root)

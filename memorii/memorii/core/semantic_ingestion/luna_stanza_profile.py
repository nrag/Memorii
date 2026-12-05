"""Closed owner-authorized profile for the English Luna and Stanza recovery lane."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.core.semantic_ingestion.linguistic_adapters import AnalyzerAssetManifest, verify_local_assets

_Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_PROFILE_DOMAIN = b"memorii.semantic-ingestion.hermes-luna-stanza-profile.v1"
DEFAULT_LUNA_MODEL = "gpt-6-luna"
LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX = "local_level2_project_assertions:luna_stanza:"
_CHECKER_DOMAIN = b"memorii.semantic-ingestion.stanza-recovery-checker.v1"
_PROCESSORS = ("tokenize", "mwt", "pos", "lemma", "depparse", "ner")
_WHEEL_SHA256 = "b5e81d742e39671de146e69f3c6ca7ff76cc4201ed07cab3083d815b2cbab544"
# English default_fast plus NER from the recorded Stanza 1.14.0 evaluation.
_STANZA_ASSET_FILES = (
    ("en/depparse/combined_nocharlm.pt", "93c7c704cc5878db89e4bfb5bb5744e138448693da65773e88a8a4f8c5983ac1"),
    ("en/lemma/combined_nocharlm.pt", "775d42962ae209d4ff2fc3a799a9438333a44aa6ede3a7368dc07afd573d79d3"),
    ("en/mwt/combined.pt", "5f7579111def1f6212c98fa8154ff964bf0eafb9218845ecfa3a1d5a931be237"),
    ("en/ner/ontonotes-ww-multi_nocharlm.pt", "611f4e85c8faf609f34f26ad90770754530826346aa6f327ca53994327a2b53c"),
    ("en/pos/combined_nocharlm.pt", "de777e494a74b387b3f64682a216b3497dbdbf76f7e69efca0ea1e16915fbf2d"),
    ("en/pretrain/conll17.pt", "edde4c195f91ba45aab3f3a6254202011f284559da8a5ead5e62ce522f819c5e"),
    ("en/tokenize/combined_nocharlm.pt", "0b67d0cc24bf9461176d854ca891706616a6eea3a7f698ccf085fcf559fa87ec"),
    ("resources.json", "4e41c1df152146fa26ed0c006a08feea7a60bb3414bb6d57dbda24ad2e3cb99c"),
)
_SPANISH_STANZA_ASSET_FILES = (
    ("es/backward_charlm/newswiki.pt", "bc1892d2d044c13668f449621cd85fac14e698aed107f9eea8fcae8f16fb595e"),
    ("es/depparse/combined_nocharlm.pt", "68a408b39c1d64f3b256c9878e2155694aa7b981c1615960104652f6f7912d44"),
    ("es/forward_charlm/newswiki.pt", "a8edffc309f86e8e31212eb15f90f188af2f93132d55a4dff17680d06308d2ea"),
    ("es/lemma/combined_nocharlm.pt", "f2e685643da60bdc2cbf6f8beb28ed92ae6478b837ed23daa17078a2745939f9"),
    ("es/mwt/combined.pt", "78bc57ae18ee8d6c9cfeb1baf0f732d88d1b266347df72bdb979391fbd3c5905"),
    ("es/ner/conll02.pt", "894dc65c55b945a2b7f2afd126803a3a5317732a40797d73559c281f29f0b18b"),
    ("es/pos/combined_nocharlm.pt", "c36d4bb92c349880976a2f49ec3cc86188a06f18a5c013623d22cee2e3132dcd"),
    ("es/pretrain/conll17.pt", "d0c4fbb5a061f5fcca8855efbae04358313a1f00526e1a744986f5180c80846b"),
    ("es/pretrain/fasttextwiki.pt", "f126cb3fb962883ba73d97f535e30eb1034afcad64d881ea2a5eb462ae2c7eb8"),
    ("es/tokenize/combined_nocharlm.pt", "7666bc5c1c171ded6c53e4c6f8f5fdb15960e7d58a3ac7b06141f0afe1ebe747"),
    ("resources.json", "4e41c1df152146fa26ed0c006a08feea7a60bb3414bb6d57dbda24ad2e3cb99c"),
)
_CHECKER_FILES = (
    "memory_evolution/language.py",
    "memory_evolution/language_support/registry.py",
    "memory_evolution/language_support/source_graph_english.py",
    "memory_evolution/language_support/source_graph_rules.py",
    "memory_evolution/language_support/source_graph_spanish.py",
    "memory_evolution/source_graph.py",
    "memory_evolution/source_graph_parser.py",
    "memory_evolution/stanza_native_syntax.py",
    "semantic_ingestion/linguistic_adapters.py",
    "semantic_ingestion/luna_proposal_corroboration.py",
    "semantic_ingestion/luna_semantic_gate.py",
    "semantic_ingestion/stanza_project_assertions.py",
)


class _StanzaAsset(BaseModel):
    path: str
    sha256: _Digest
    model_config = ConfigDict(extra="forbid", frozen=True)


class LunaStanzaAssetInventory(BaseModel):
    """Exact staged bytes of the package-pinned English Stanza model."""

    files: tuple[_StanzaAsset, ...] = Field(min_length=8, max_length=8)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _require_pinned_inventory(self) -> Self:
        if tuple((item.path, item.sha256) for item in self.files) != _STANZA_ASSET_FILES:
            raise ValueError("English Stanza recovery requires the pinned asset inventory")
        return self

    @classmethod
    def pinned(cls) -> Self:
        return cls(files=tuple(_StanzaAsset(path=path, sha256=digest) for path, digest in _STANZA_ASSET_FILES))

    def analyzer_manifest(self) -> AnalyzerAssetManifest:
        return AnalyzerAssetManifest(
            analyzer_id="source-graph-stanza-en",
            analyzer_kind="stanza",
            library_version="1.14.0",
            adapter_version="1",
            supported_languages=("en",),
            processor_configuration=_PROCESSORS,
            files=tuple((item.path, item.sha256) for item in self.files),
            distribution_wheel_sha256=_WHEEL_SHA256,
        )


class LunaStanzaSpanishAssetInventory(BaseModel):
    """The independently pinned Spanish Stanza language-pack assets."""

    files: tuple[_StanzaAsset, ...] = Field(min_length=11, max_length=11)
    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_validator(mode="after")
    def _require_pinned_inventory(self) -> Self:
        if tuple((item.path, item.sha256) for item in self.files) != _SPANISH_STANZA_ASSET_FILES:
            raise ValueError("Spanish Stanza recovery requires the pinned asset inventory")
        return self

    @classmethod
    def pinned(cls) -> Self:
        return cls(files=tuple(_StanzaAsset(path=path, sha256=digest) for path, digest in _SPANISH_STANZA_ASSET_FILES))

    def analyzer_manifest(self) -> AnalyzerAssetManifest:
        return AnalyzerAssetManifest(
            analyzer_id="source-graph-stanza-es", analyzer_kind="stanza",
            library_version="1.14.0", adapter_version="1", supported_languages=("es",),
            processor_configuration=_PROCESSORS,
            files=tuple((item.path, item.sha256) for item in self.files),
            distribution_wheel_sha256=_WHEEL_SHA256,
        )


def recovery_stanza_manifest_digest(
    english: AnalyzerAssetManifest, spanish: AnalyzerAssetManifest | None,
) -> str:
    english_digest = english.contract().manifest_digest
    if spanish is None:
        return english_digest
    return contract_digest(
        b"memorii.semantic-ingestion.luna-stanza-language-manifests.v1",
        {"en": english_digest, "es": spanish.contract().manifest_digest},
    )


def luna_stanza_checker_fingerprint() -> str:
    package_root = files("memorii.core")
    sources = {name: sha256(package_root.joinpath(name).read_bytes()).hexdigest() for name in _CHECKER_FILES}
    return contract_digest(_CHECKER_DOMAIN, sources)


class LunaStanzaProfileAuthorization(BaseModel):
    """One local authorization extending current owner consent for one installation."""

    schema_id: Literal["memorii.hermes.luna_stanza_profile_authorization"]
    schema_version: Literal[1]
    operator_acknowledgement: Literal["luna_egress_stanza_validated_memory"]
    installation_id: _Digest
    bootstrap_sidecar_digest: _Digest
    model: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,79}$")
    model_release_sha256: _Digest
    stanza_assets: LunaStanzaAssetInventory
    stanza_manifest_digest: _Digest
    checker_fingerprint: _Digest
    spanish_stanza_assets: LunaStanzaSpanishAssetInventory | None = None
    spanish_stanza_manifest_digest: _Digest | None = None
    profile_digest: _Digest

    model_config = ConfigDict(extra="forbid", frozen=True)

    @model_serializer(mode="wrap")
    def _serialize_optional_language_pack(self, handler):
        values = handler(self)
        if self.spanish_stanza_assets is None:
            values.pop("spanish_stanza_assets", None)
            values.pop("spanish_stanza_manifest_digest", None)
        return values

    @model_validator(mode="after")
    def _require_profile_identity(self) -> Self:
        if self.stanza_manifest_digest != self.stanza_assets.analyzer_manifest().contract().manifest_digest:
            raise ValueError("Stanza recovery manifest binding is invalid")
        if (self.spanish_stanza_assets is None) != (self.spanish_stanza_manifest_digest is None):
            raise ValueError("Spanish Stanza recovery manifest binding is incomplete")
        if (
            self.spanish_stanza_assets is not None
            and self.spanish_stanza_manifest_digest != self.spanish_stanza_assets.analyzer_manifest().contract().manifest_digest
        ):
            raise ValueError("Spanish Stanza recovery manifest binding is invalid")
        if self.profile_digest != contract_digest(
            _PROFILE_DOMAIN, self.model_dump(mode="python", exclude={"profile_digest"})
        ):
            raise ValueError("Luna/Stanza profile digest is invalid")
        return self

    @classmethod
    def issue(
        cls,
        *,
        installation_id: str,
        bootstrap_sidecar_digest: str,
        model_release_sha256: str,
        stanza_assets: LunaStanzaAssetInventory,
        spanish_stanza_assets: LunaStanzaSpanishAssetInventory | None = None,
        model: str = DEFAULT_LUNA_MODEL,
    ) -> Self:
        body = {
            "schema_id": "memorii.hermes.luna_stanza_profile_authorization",
            "schema_version": 1,
            "operator_acknowledgement": "luna_egress_stanza_validated_memory",
            "installation_id": installation_id,
            "bootstrap_sidecar_digest": bootstrap_sidecar_digest,
            "model": model,
            "model_release_sha256": model_release_sha256,
            "stanza_assets": stanza_assets.model_dump(mode="python"),
            "stanza_manifest_digest": stanza_assets.analyzer_manifest().contract().manifest_digest,
            "checker_fingerprint": luna_stanza_checker_fingerprint(),
        }
        if spanish_stanza_assets is not None:
            body["spanish_stanza_assets"] = spanish_stanza_assets.model_dump(mode="python")
            body["spanish_stanza_manifest_digest"] = spanish_stanza_assets.analyzer_manifest().contract().manifest_digest
        return cls.model_validate({**body, "profile_digest": contract_digest(_PROFILE_DOMAIN, body)})


@dataclass(frozen=True)
class VerifiedLunaStanzaProfile:
    """A locally verified profile and its fixed, verified Stanza model directory."""

    authorization: LunaStanzaProfileAuthorization
    asset_root: Path

    @classmethod
    def verify(
        cls,
        *,
        authorization: LunaStanzaProfileAuthorization,
        installation_id: str,
        bootstrap_sidecar_digest: str,
        asset_root: Path,
    ) -> Self:
        if (authorization.installation_id, authorization.bootstrap_sidecar_digest) != (
            installation_id, bootstrap_sidecar_digest
        ):
            raise ValueError("Luna/Stanza profile does not bind current owner consent")
        if authorization.checker_fingerprint != luna_stanza_checker_fingerprint():
            raise ValueError("Luna/Stanza profile does not bind the installed independent checker")
        if asset_root.is_symlink():
            raise ValueError("Luna/Stanza asset directory cannot be a symbolic link")
        verify_local_assets(manifest=authorization.stanza_assets.analyzer_manifest(), asset_root=asset_root)
        if authorization.spanish_stanza_assets is not None:
            verify_local_assets(manifest=authorization.spanish_stanza_assets.analyzer_manifest(), asset_root=asset_root)
        return cls(authorization=authorization, asset_root=asset_root.resolve(strict=True))

    @property
    def profile_digest(self) -> str:
        return self.authorization.profile_digest

    @property
    def model(self) -> str:
        return self.authorization.model

    @property
    def model_release_sha256(self) -> str:
        return self.authorization.model_release_sha256

    @property
    def egress_classification(self) -> str:
        return LUNA_STANZA_EGRESS_CLASSIFICATION_PREFIX + self.profile_digest

    @property
    def stanza_manifest(self) -> AnalyzerAssetManifest:
        return self.authorization.stanza_assets.analyzer_manifest()

    @property
    def stanza_manifest_digest(self) -> str:
        return recovery_stanza_manifest_digest(self.stanza_manifest, self.spanish_stanza_manifest)

    @property
    def spanish_stanza_manifest(self) -> AnalyzerAssetManifest | None:
        assets = self.authorization.spanish_stanza_assets
        return assets.analyzer_manifest() if assets is not None else None

    @property
    def checker_fingerprint(self) -> str:
        return self.authorization.checker_fingerprint

    @property
    def installation_id(self) -> str:
        return self.authorization.installation_id

    @property
    def bootstrap_sidecar_digest(self) -> str:
        return self.authorization.bootstrap_sidecar_digest

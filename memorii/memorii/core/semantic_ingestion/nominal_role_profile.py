"""Opt-in, versioned installation selection for nominal role evidence."""
from __future__ import annotations

from hashlib import sha256
from importlib.resources import files
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

from memorii.core.semantic_ingestion.contracts import contract_digest
from memorii.core.semantic_ingestion.nominal_role_replay import directory_fingerprint
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphAsset, OpenGraphProfileSelectionV2

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
    from memorii.core.semantic_ingestion.relational_noun_candidates import RelationalNounPattern
    from memorii.core.semantic_ingestion.relational_noun_qualification import (
        RelationalNounSelection,
        RelationalScopePolicy,
    )

_DIGEST = r"^[0-9a-f]{64}$"
_CODE = (
    "nominal_planning_authentication.py", "nominal_planning_context.py", "nominal_overlay_rederivation.py", "nominal_qualification_context.py", "nominal_enrollment.py", "nominal_role_profile.py", "nominal_role_qualification.py", "nominal_role_resources.py", "nominal_role_replay.py",
    "nominal_role_records.py", "nominal_role_candidates.py", "nominal_normalization_overlay.py",
    "raw_analysis_capture.py", "source_name_refinement.py", "relational_noun_candidates.py", "relational_noun_qualification.py",
    "relational_noun_records.py",
)


def nominal_component_fingerprint() -> str:
    root = files("memorii.core.semantic_ingestion")
    return contract_digest(b"memorii.semantic-ingestion.nominal-components.v1", {
        name: sha256(root.joinpath(name).read_bytes()).hexdigest() for name in _CODE
    })


class NominalDependencyStepV1(BaseModel):
    direction: Literal["up", "down"]
    relations: tuple[str, ...] = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_relations(self) -> Self:
        if self.relations != tuple(sorted(set(self.relations))) or any(not item for item in self.relations):
            raise ValueError("dependency relations must be nonempty, sorted and unique")
        return self


class RelationalNounPatternV1(BaseModel):
    predicate_upos: tuple[str, ...] = Field(min_length=1)
    subject_path: tuple[NominalDependencyStepV1, ...] = Field(min_length=1)
    object_path: tuple[NominalDependencyStepV1, ...] = Field(min_length=1)
    assertion_path: tuple[NominalDependencyStepV1, ...] = Field(min_length=1)
    assertion_upos: tuple[str, ...] = Field(min_length=1)
    name_component_upos: tuple[str, ...] = ()
    label_mode: Literal["head", "verb_marker", "verb_argument", "assertion"] = "head"
    type_head_upos: tuple[str, ...] = ()
    label_end_path: tuple[NominalDependencyStepV1, ...] = ()
    assertion_scope: Literal["sentence", "prefix_through_roles"] = "sentence"
    continuation_path: tuple[NominalDependencyStepV1, ...] = ()
    continuation_relations: tuple[str, ...] = ()
    boundary_relations: tuple[str, ...] = ()
    boundary_lemmas: tuple[str, ...] = ()
    continuation_extra_paths: tuple[tuple[NominalDependencyStepV1, ...], ...] = ()
    following_subject_path: tuple[NominalDependencyStepV1, ...] = ()
    following_marker_path: tuple[NominalDependencyStepV1, ...] = ()
    following_marker_upos: tuple[str, ...] = ()
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    def _canonical_contract_field_names(self) -> tuple[str, ...]:
        return tuple(name for name in type(self).model_fields
                     if not (name == "label_mode" and self.label_mode == "head")
                     and not (name == "type_head_upos" and not self.type_head_upos)
                     and not (name == "label_end_path" and not self.label_end_path)
                     and not (name == "assertion_scope" and self.assertion_scope == "sentence")
                     and not (name in {"continuation_path", "continuation_relations", "boundary_relations", "boundary_lemmas", "continuation_extra_paths", "following_subject_path", "following_marker_path", "following_marker_upos"}
                              and not getattr(self, name)))

    @model_serializer(mode="wrap")
    def serialize(self, handler):
        value = handler(self)
        # Preserve existing V1 selection and persisted codec bytes.
        if self.label_mode == "head":
            value.pop("label_mode", None)
        if not self.type_head_upos:
            value.pop("type_head_upos", None)
        if not self.label_end_path:
            value.pop("label_end_path", None)
        if self.assertion_scope == "sentence":
            value.pop("assertion_scope", None)
        for name in ("continuation_path", "continuation_relations", "boundary_relations", "boundary_lemmas", "continuation_extra_paths", "following_subject_path", "following_marker_path", "following_marker_upos"):
            if not getattr(self, name):
                value.pop(name, None)
        return value

    @model_validator(mode="after")
    def validate_pattern(self) -> Self:
        if (self.boundary_relations != tuple(sorted(set(self.boundary_relations)))
                or self.boundary_lemmas != tuple(sorted(set(self.boundary_lemmas)))
                or self.following_marker_upos != tuple(sorted(set(self.following_marker_upos)))
                or self.continuation_relations != tuple(sorted(set(self.continuation_relations)))):
            raise ValueError("boundary grammar must be sorted and unique")
        self.runtime()
        return self

    def runtime(self) -> RelationalNounPattern:
        from memorii.core.semantic_ingestion.relational_noun_candidates import DependencyStep, RelationalNounPattern

        def path(items: tuple[NominalDependencyStepV1, ...]) -> tuple[DependencyStep, ...]:
            return tuple(DependencyStep(item.direction, frozenset(item.relations)) for item in items)
        return RelationalNounPattern(frozenset(self.predicate_upos), path(self.subject_path), path(self.object_path),
                                     path(self.assertion_path), frozenset(self.assertion_upos),
                                     frozenset(self.name_component_upos), self.label_mode, frozenset(self.type_head_upos),
                                     path(self.label_end_path), self.assertion_scope, path(self.continuation_path),
                                     frozenset(self.continuation_relations), frozenset(self.boundary_relations),
                                     frozenset(self.boundary_lemmas),
                                     tuple(path(extra) for extra in self.continuation_extra_paths),
                                     path(self.following_subject_path), path(self.following_marker_path),
                                     frozenset(self.following_marker_upos))


class RelationalNounScopeV1(BaseModel):
    allowed_dependencies: tuple[str, ...] = Field(min_length=1)
    forbidden_lemmas: tuple[str, ...] = Field(min_length=1)
    forbidden_features: tuple[tuple[str, str], ...] = Field(min_length=1)
    terminal_punctuation: tuple[str, ...]
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_policy(self) -> Self:
        self.runtime()
        return self

    def runtime(self) -> RelationalScopePolicy:
        from memorii.core.semantic_ingestion.relational_noun_qualification import RelationalScopePolicy

        return RelationalScopePolicy(frozenset(self.allowed_dependencies), frozenset(self.forbidden_lemmas),
                                     frozenset(self.forbidden_features), frozenset(self.terminal_punctuation))


class RelationalNounPackV1(BaseModel):
    stanza_patterns: tuple[RelationalNounPatternV1, ...] = Field(min_length=1)
    spacy_patterns: tuple[RelationalNounPatternV1, ...] = Field(min_length=1)
    stanza_scope: RelationalNounScopeV1
    spacy_scope: RelationalNounScopeV1
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class NominalLanguagePackV1(BaseModel):
    language: str = Field(min_length=1)
    label_language: str | None = None
    index_kind: Literal["wordnet_direct", "omw_synset"]
    omw_member: str | None = None
    relational_noun: RelationalNounPackV1 | None = None
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_index(self) -> Self:
        if ((self.index_kind == "omw_synset") != (self.omw_member is not None)
                or self.label_language == ""):
            raise ValueError("nominal language pack must identify its source index")
        return self


class NominalCapabilityConfigV1(BaseModel):
    """Operator-supplied local asset inventory and language-pack policies."""
    wordnet: OpenGraphAsset
    multilingual: OpenGraphAsset
    nomlex: OpenGraphAsset
    role_model_relative_path: str = Field(min_length=1)
    role_model_fingerprint: str = Field(pattern=_DIGEST)
    language_packs: tuple[NominalLanguagePackV1, ...] = Field(min_length=1)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class NominalCapabilitySelectionV1(BaseModel):
    schema_id: Literal["memorii.semantic_ingestion.nominal_capability_selection"]
    schema_version: Literal[1]
    base_profile_selection_digest: str = Field(pattern=_DIGEST)
    components_fingerprint: str = Field(pattern=_DIGEST)
    wordnet: OpenGraphAsset
    multilingual: OpenGraphAsset
    nomlex: OpenGraphAsset
    role_model_relative_path: str = Field(min_length=1)
    role_model_fingerprint: str = Field(pattern=_DIGEST)
    language_packs: tuple[NominalLanguagePackV1, ...] = Field(min_length=1)
    selection_digest: str = Field(pattern=_DIGEST)
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        path = PurePosixPath(self.role_model_relative_path)
        if (path.is_absolute() or path.as_posix() != self.role_model_relative_path
                or any(part in {".", ".."} for part in path.parts)):
            raise ValueError("nominal role model path must be canonical and relative")
        languages = tuple(pack.language for pack in self.language_packs)
        if (languages != tuple(sorted(set(languages)))
                or any(pack.label_language is not None and pack.label_language not in languages
                       for pack in self.language_packs)):
            raise ValueError("nominal language packs must be sorted, unique and bind available label languages")
        if self.selection_digest != contract_digest(
            b"memorii.semantic-ingestion.nominal-capability-selection.v1",
            self.model_dump(mode="python", exclude={"selection_digest"}),
        ):
            raise ValueError("nominal selection digest mismatch")
        return self

    @classmethod
    def create(cls, *, base_profile: OpenGraphProfileSelectionV2, wordnet: OpenGraphAsset,
               multilingual: OpenGraphAsset, nomlex: OpenGraphAsset, role_model_relative_path: str,
               role_model_fingerprint: str, language_packs: tuple[NominalLanguagePackV1, ...]) -> Self:
        body = {"schema_id": "memorii.semantic_ingestion.nominal_capability_selection", "schema_version": 1,
                "base_profile_selection_digest": base_profile.selection_digest,
                "components_fingerprint": nominal_component_fingerprint(), "wordnet": wordnet,
                "multilingual": multilingual, "nomlex": nomlex, "role_model_relative_path": role_model_relative_path,
                "role_model_fingerprint": role_model_fingerprint, "language_packs": language_packs}
        return cls.model_validate({**body, "selection_digest": contract_digest(
            b"memorii.semantic-ingestion.nominal-capability-selection.v1", body,
        )})

    def verify_inputs(self, *, base_profile: OpenGraphProfileSelectionV2, asset_root: Path) -> None:
        if (self.base_profile_selection_digest != base_profile.selection_digest
                or self.components_fingerprint != nominal_component_fingerprint()
                or not {pack.language for pack in self.language_packs}
                       <= {pair.language for pair in base_profile.language_pairs}):
            raise ValueError("nominal capability does not match selected base profile and components")
        if asset_root.is_symlink():
            raise ValueError("nominal capability asset root cannot be a symbolic link")
        root = asset_root.resolve(strict=True)
        for asset in (self.wordnet, self.multilingual, self.nomlex):
            path = root.joinpath(asset.relative_path)
            resolved = path.resolve(strict=True)
            if path.is_symlink() or root not in resolved.parents or not resolved.is_file():
                raise ValueError("nominal lexical asset is outside the selected root")
            digest = sha256()
            with resolved.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != asset.sha256:
                raise ValueError("nominal lexical asset digest mismatch")
        model = root.joinpath(self.role_model_relative_path)
        resolved = model.resolve(strict=True)
        if model.is_symlink() or root not in resolved.parents or not resolved.is_dir():
            raise ValueError("nominal role model is outside the selected root")
        if directory_fingerprint(resolved) != self.role_model_fingerprint:
            raise ValueError("nominal role model fingerprint mismatch")


def selected_relational_noun_policy(
    *, capability: NominalCapabilitySelectionV1, base_profile: OpenGraphProfileSelectionV2,
    asset_root: Path, language: str, bundle: RawAnalysisBundleV1,
) -> RelationalNounSelection:
    """Resolve independently enrolled parser policies for one retained segment."""
    from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
    from memorii.core.semantic_ingestion.relational_noun_qualification import (
        RelationalNounLanePolicy,
        RelationalNounSelection,
    )

    capability.verify_inputs(base_profile=base_profile, asset_root=asset_root)
    if not isinstance(bundle, RawAnalysisBundleV1) or bundle.selection_digest != capability.selection_digest:
        raise ValueError("raw analyzer bundle is not bound to the selected nominal capability")
    packs = tuple(pack for pack in capability.language_packs if pack.language == language)
    pairs = tuple(pair for pair in base_profile.language_pairs if pair.language == language)
    if len(packs) != 1 or len(pairs) != 1 or packs[0].relational_noun is None:
        raise ValueError("language does not have an enrolled relational noun policy")
    policy, pair = packs[0].relational_noun, pairs[0]
    stanza_manifest, spacy_manifest = pair.stanza.manifest().contract(), pair.spacy.manifest().contract()
    if (bundle.stanza.analysis.analyzer_manifest_digest != stanza_manifest.manifest_digest
            or bundle.stanza.analysis.analyzer_fingerprint != stanza_manifest.analyzer_fingerprint
            or bundle.spacy.analysis.analyzer_manifest_digest != spacy_manifest.manifest_digest
            or bundle.spacy.analysis.analyzer_fingerprint != spacy_manifest.analyzer_fingerprint):
        raise ValueError("raw bundle analyzers do not match the selected language pair")
    stanza = RelationalNounLanePolicy(stanza_manifest.manifest_digest, stanza_manifest.analyzer_fingerprint,
                                     tuple(p.runtime() for p in policy.stanza_patterns), policy.stanza_scope.runtime())
    spacy = RelationalNounLanePolicy(spacy_manifest.manifest_digest, spacy_manifest.analyzer_fingerprint,
                                    tuple(p.runtime() for p in policy.spacy_patterns), policy.spacy_scope.runtime())
    return RelationalNounSelection(capability.selection_digest, bundle.source_id, bundle.source_digest,
                                   bundle.preparation_fingerprint, bundle.segment_id,
                                   bundle.stanza.analysis.segment_language_route_digest, stanza, spacy)

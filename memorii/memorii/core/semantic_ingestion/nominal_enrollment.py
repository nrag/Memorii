"""Explicit host enrollment for opt-in local nominal extraction assets.

Enrollment provides source candidates and replayable evidence only. Publication
remains disabled until the atomic checkpoint accepts and verifies the sidecar.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from memorii.core.semantic_ingestion.contracts import BootstrapLinguisticAnalysisRequestV3, LinguisticAnalysis
from memorii.core.semantic_ingestion.nominal_role_profile import (
    NominalCapabilitySelectionV1,
    selected_relational_noun_policy,
)
from memorii.core.semantic_ingestion.nominal_role_replay import LocalTokenRoleAnalyzer, NominalResourceReplayer
from memorii.core.semantic_ingestion.nominal_role_resources import (
    LanguageIndex,
    ResourceFile,
    source_nominal_candidates,
)
from memorii.core.semantic_ingestion.raw_analysis_capture import RawAnalysisBundleV1
from memorii.core.semantic_ingestion.source_literal_v3_lanes import SourceLiteralV3LaneSet

if TYPE_CHECKING:
    from memorii.core.semantic_ingestion.nominal_role_resources import NominalCandidate
    from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphAsset
    from memorii.core.semantic_ingestion.relational_noun_candidates import RelationalNounPattern
    from memorii.core.semantic_ingestion.relational_noun_qualification import RelationalNounSelection


class EnrolledNominalCapability:
    """Host-owned selection and local source-only analysis resources."""

    def __init__(self, *, lanes: SourceLiteralV3LaneSet, selection: NominalCapabilitySelectionV1) -> None:
        selection.verify_inputs(base_profile=lanes.selection, asset_root=lanes.asset_root)
        self._lanes = lanes
        self.selection = selection
        self._asset_root = lanes.asset_root.resolve(strict=True)
        self._analyzer: LocalTokenRoleAnalyzer | None = None

    @property
    def base_lanes(self) -> SourceLiteralV3LaneSet:
        return self._lanes

    def label_language(self, source_language: str) -> str:
        packs = tuple(pack for pack in self.selection.language_packs if pack.language == source_language)
        if len(packs) != 1:
            raise ValueError("nominal source language pack is not selected")
        return packs[0].label_language or source_language

    def stanza_candidate_patterns(self) -> dict[str, tuple[RelationalNounPattern, ...]]:
        """Return only pack-selected source-candidate syntax, not write authority."""
        return {pack.language: tuple(pattern.runtime() for pattern in pack.relational_noun.stanza_patterns)
                for pack in self.selection.language_packs if pack.relational_noun is not None}

    def stanza_nominal_providers(
        self, *, label_language: str | None = None,
    ) -> dict[str, Callable[[str], tuple[NominalCandidate, ...]]]:
        """Select source-only lexical suggestions before recovery qualification."""
        if label_language is not None:
            self._pack(label_language)
        wordnet = ResourceFile(self._asset_root / self.selection.wordnet.relative_path, self.selection.wordnet.sha256)
        multilingual = ResourceFile(self._asset_root / self.selection.multilingual.relative_path, self.selection.multilingual.sha256)
        nomlex = ResourceFile(self._asset_root / self.selection.nomlex.relative_path, self.selection.nomlex.sha256)

        def provider(source: LanguageIndex, target: LanguageIndex) -> Callable[[str], tuple[NominalCandidate, ...]]:
            def lookup(lemma: str) -> tuple[NominalCandidate, ...]:
                return source_nominal_candidates(wordnet=wordnet, omw=multilingual, nomlex=nomlex,
                    source_pack=source, target_pack=target, source_lemma=lemma)
            return lookup
        return {pack.language: provider(self._pack(pack.language),
                                        self._pack(label_language or pack.label_language or pack.language))
                for pack in self.selection.language_packs}

    def _pack(self, language: str) -> LanguageIndex:
        selected = tuple(pack for pack in self.selection.language_packs if pack.language == language)
        if len(selected) != 1:
            raise ValueError("nominal language pack is not selected")
        pack, = selected
        return LanguageIndex(language=pack.language, kind=pack.index_kind, omw_member=pack.omw_member)

    def replayer(self, *, source_language: str, label_language: str) -> NominalResourceReplayer:
        """Load the selected source-only role model and explicit lexical packs."""
        source_pack, target_pack = self._pack(source_language), self._pack(label_language)
        # Repeat verification at load; resources are separately verified on replay.
        self.selection.verify_inputs(base_profile=self._lanes.selection, asset_root=self._asset_root)
        if self._analyzer is None:
            self._analyzer = LocalTokenRoleAnalyzer(
                model_path=self._asset_root / self.selection.role_model_relative_path,
                fingerprint=self.selection.role_model_fingerprint,
            )
        def resource(asset: OpenGraphAsset) -> ResourceFile:
            return ResourceFile(path=self._asset_root / asset.relative_path, sha256=asset.sha256)
        return NominalResourceReplayer(
            resource(self.selection.wordnet), resource(self.selection.multilingual), resource(self.selection.nomlex),
            source_pack, target_pack, self._analyzer,
        )

    def capture_pair(
        self, *, stanza_request: BootstrapLinguisticAnalysisRequestV3,
        spacy_request: BootstrapLinguisticAnalysisRequestV3,
    ) -> tuple[LinguisticAnalysis, LinguisticAnalysis, RawAnalysisBundleV1] | None:
        """Capture both selected source lanes without modifying literal results."""
        first, second = stanza_request.segment, spacy_request.segment
        if ((first.source_id, first.source_digest, first.preparation_fingerprint, first.segment_id)
                != (second.source_id, second.source_digest, second.preparation_fingerprint, second.segment_id)):
            raise ValueError("analyzer requests do not address the same source segment")
        stanza, raw_stanza = self._lanes.stanza_with_raw(stanza_request, selection_digest=self.selection.selection_digest)
        spacy, raw_spacy = self._lanes.spacy_with_raw(spacy_request, selection_digest=self.selection.selection_digest)
        if stanza is None or spacy is None or raw_stanza is None or raw_spacy is None:
            return None
        bundle = RawAnalysisBundleV1.create(
            selection_digest=self.selection.selection_digest, source_id=first.source_id, source_digest=first.source_digest,
            preparation_fingerprint=first.preparation_fingerprint, segment_id=first.segment_id,
            stanza=raw_stanza, spacy=raw_spacy,
        )
        return stanza, spacy, bundle

    def relational_policy(self, *, language: str, bundle: RawAnalysisBundleV1) -> RelationalNounSelection:
        return selected_relational_noun_policy(capability=self.selection, base_profile=self._lanes.selection,
                                               asset_root=self._asset_root, language=language, bundle=bundle)


def enroll_nominal_capability(
    *, lanes: SourceLiteralV3LaneSet, selection: NominalCapabilitySelectionV1,
) -> EnrolledNominalCapability:
    """Enroll only when the host explicitly selects and verifies this capability."""
    if not isinstance(lanes, SourceLiteralV3LaneSet) or not isinstance(selection, NominalCapabilitySelectionV1):
        raise ValueError("nominal enrollment requires selected base lanes and capability")
    return EnrolledNominalCapability(lanes=lanes, selection=selection)

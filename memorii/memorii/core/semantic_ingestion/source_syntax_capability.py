"""Explicit multilingual source-syntax selection; it does not assert meanings."""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from importlib.resources import files
from typing import Literal, Self

from pydantic import Field, model_validator

from memorii.core.semantic_ingestion.contracts import BootstrapSemanticProposalRequestV3, _ContentAddressedContract
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import CurrentBootstrapV3Materialization
from memorii.core.semantic_ingestion.detected_source_contracts import BootstrapDetectedSegmentLanguageRoute
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphProfileSelectionV2
from memorii.core.semantic_ingestion.source_mention_capability import (
    EnrolledSourceMentionCapability,
    SourceMentionCapabilitySelection,
)
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1, observe_source_syntax


def source_syntax_component_fingerprint() -> str:
    root = files("memorii.core.semantic_ingestion")
    digest = sha256(b"memorii.semantic-ingestion.source-syntax-components.v1\0")
    for name in ("detected_syntax_qualification.py", "source_syntax_capability.py", "source_syntax_observation.py", "source_syntax_publication.py",
                 "source_syntax_rederivation.py", "source_syntax_read.py", "source_selected_capture.py"):
        digest.update(len(name).to_bytes(4, "big"))
        digest.update(name.encode("utf-8"))
        digest.update(sha256(root.joinpath(name).read_bytes()).digest())
    return digest.hexdigest()


class SourceSyntaxCapabilitySelectionV1(_ContentAddressedContract):
    schema_version: Literal[1]
    base_mention_selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    component_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    language_packs: tuple[SourceSyntaxPackV1, ...] = Field(min_length=1)
    selection_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    _digest_domain = b"memorii.semantic-ingestion.source-syntax-capability-selection.v1"
    _digest_field = "selection_digest"

    @classmethod
    def create(cls, **values: object) -> SourceSyntaxCapabilitySelectionV1:
        return super().create(schema_version=1, **values)

    @model_validator(mode="after")
    def _languages(self) -> Self:
        languages = tuple(item.language for item in self.language_packs)
        if languages != tuple(sorted(set(languages))):
            raise ValueError("syntax language packs must be unique and sorted")
        return self

    def verify_base(self, *, mentions: SourceMentionCapabilitySelection, base: OpenGraphProfileSelectionV2) -> None:
        selected = type(self).model_validate(self.model_dump(mode="python"))
        mentions.verify_base(base=base)
        available = {pair.language for pair in base.language_pairs}
        if (selected.base_mention_selection_digest != mentions.selection_digest
                or selected.component_fingerprint != source_syntax_component_fingerprint()
                or not {pack.language for pack in selected.language_packs}.issubset(available)):
            raise ValueError("syntax capability differs from selected source analyzers or language packs")

    def verify_inputs(self, *, mentions: EnrolledSourceMentionCapability) -> None:
        self.verify_base(mentions=mentions.selection, base=mentions.base_lanes.selection)


class EnrolledSourceSyntaxCapability:
    """Use selected analyzers to observe tokens and phrases, without semantic claims."""

    def __init__(self, *, mentions: EnrolledSourceMentionCapability, selection: SourceSyntaxCapabilitySelectionV1,
                 is_current: Callable[[], bool]) -> None:
        if not isinstance(mentions, EnrolledSourceMentionCapability) or not is_current():
            raise ValueError("source syntax capability is unavailable")
        selection.verify_inputs(mentions=mentions)
        self._mentions, self._selection, self._is_current = mentions, selection, is_current

    @property
    def selection(self) -> SourceSyntaxCapabilitySelectionV1:
        return self._selection

    @property
    def mentions(self) -> EnrolledSourceMentionCapability:
        return self._mentions

    def is_current(self) -> bool:
        if not self._is_current() or not self._mentions.is_current():
            return False
        try:
            self._selection.verify_inputs(mentions=self._mentions)
        except (OSError, ValueError):
            return False
        return self._is_current() and self._mentions.is_current()

    def capture(self, *, request: BootstrapSemanticProposalRequestV3, material: CurrentBootstrapV3Materialization):
        if not self.is_current():
            return None
        route = request.segment.bootstrap_projection.bootstrap_route
        if not isinstance(route, BootstrapDetectedSegmentLanguageRoute):
            return None
        pack = next((item for item in self._selection.language_packs if item.language == route.selected_language), None)
        if pack is None:
            return None
        captured = self._mentions.capture(request=request, material=material)
        if captured is None:
            return None
        selection, bundle, _ = captured
        result = observe_source_syntax(source=material.source, bundle=bundle, selection=selection, pack=pack)
        if result.status != "complete" or not self.is_current():
            return None
        return selection, bundle, pack, result

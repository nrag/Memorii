"""Local Level 2 operator authorization for the installed Hermes provider.

This module only creates and validates the installation-bound configuration
record.  It deliberately does not construct a semantic runtime or OpenAI
client; that belongs to the later production factory composition slice.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import tempfile
from collections import Counter
from collections.abc import Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Final, NoReturn, cast

from memorii.core.memory_plane import JsonlMemoryPlaneStore, MemoryPlaneService
from memorii.core.memory_plane.file_lock import locked_file
from memorii.core.memory_plane.models import CanonicalMemoryRecord
from memorii.core.persistence.factory import open_managed_partition
from memorii.core.semantic_ingestion.linguistic_adapters import LinguisticAdapterUnavailable
from memorii.core.semantic_ingestion.luna_stanza_profile import (
    DEFAULT_LUNA_MODEL,
    LunaStanzaAssetInventory,
    LunaStanzaProfileAuthorization,
    LunaStanzaSpanishAssetInventory,
    VerifiedLunaStanzaProfile,
)
from memorii.core.semantic_ingestion.model_sentence_profile import (
    ModelSentenceSelection,
)
from memorii.core.semantic_ingestion.model_sentence_segmentation import SentenceSegmentationPolicy
from memorii.core.semantic_ingestion.nominal_role_profile import (
    NominalCapabilityConfigV1,
    NominalCapabilitySelectionV1,
)
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphProfileSelection,
    OpenGraphProfileSelectionV2,
    OpenGraphQualifierUnavailable,
    OpenGraphStanzaPack,
    StanzaOnlyProfileSelectionV1,
    require_open_graph_qualifier,
)
from memorii.core.semantic_ingestion.source_clause_capability import (
    SourceClauseSelectionV1,
    source_clause_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_clause_evidence import SourceClausePackV1
from memorii.core.semantic_ingestion.source_event_capability import (
    EventLanguagePack,
    SourceEventCapabilitySelection,
    source_event_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_literal_date_overlay import (
    SourceLiteralDateSelectionV1,
    source_literal_date_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_literal_date_role import SourceDateRolePackV1, SourceLiteralDateSelectionV2
from memorii.core.semantic_ingestion.source_mention_capability import (
    SourceMentionCapabilitySelection,
    SourceMentionCapabilitySelectionV2,
    SourceMentionLabelPackV1,
    source_mention_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_nominal_date_capability import (
    SourceNominalDateSelectionV1,
    source_nominal_date_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_nominal_date_observation import NominalDatePackV1
from memorii.core.semantic_ingestion.source_syntax_capability import (
    SourceSyntaxCapabilitySelectionV1,
    source_syntax_component_fingerprint,
)
from memorii.core.semantic_ingestion.source_syntax_observation import SourceSyntaxPackV1
from memorii.stores.sqlite.private_storage import read_private_file

_SCHEMA_ID: Final = "memorii.semantic_ingestion.local_level2_sidecar"
_AUTHORIZATION_SCHEMA_ID: Final = "memorii.semantic_ingestion.local_level2_profile_authorization"
_AUTHORIZATION_DOMAIN: Final = b"memorii.local_level2_authorization.v1\0"
_SIDECAR_DOMAIN: Final = b"memorii.local_level2_sidecar.v1\0"
_INSTALLATION_DOMAIN: Final = b"memorii.local_level2_installation.v1\0"
_HOME_DOMAIN: Final = b"memorii.local_level2_home.v1\0"
_PROFILE_ID: Final = "memorii.project_assertions"
_PROFILE_VERSION: Final = 1
_PROFILE_SELECTION: Final = "memorii.project_assertions@1"
_MODEL_ID: Final = "gpt-4.1-nano"
_ACKNOWLEDGEMENT: Final = "local_level2_openai_egress"
_AUTHORIZATION_LIFETIME: Final = timedelta(days=7)
_RETAINED_PROFILE_MAX_BYTES: Final = 8192
_STRUCTURED_TOOL_SCHEMA: Final = "memorii.hermes.local_structured_tool_authorization"
_STRUCTURED_TOOL_DOMAIN: Final = b"memorii.hermes.local-structured-tool-authorization.v1\0"
_STRUCTURED_TOOL_ACK: Final = "local_structured_fact_no_egress"
_STRUCTURED_TOOL_FIELDS: Final = frozenset({"schema_id", "schema_version", "installation_id", "hermes_home_digest", "bootstrap_sidecar_digest", "profile_selection", "profile_manifest_digest", "issued_at", "expires_at", "operator_acknowledgement", "authorization_digest"})
_LUNA_STANZA_PROFILE: Final = "local-luna-stanza.json"
_LUNA_STANZA_ASSETS: Final = "luna-stanza-assets"
_OPEN_GRAPH_PROFILE: Final = "local-open-graph.json"
_OPEN_GRAPH_ASSETS: Final = "open-graph-assets"
_OPEN_GRAPH_PROFILE_MAX_BYTES: Final = 262_144
_STANZA_ONLY_PROFILE: Final = "local-stanza-only.json"
_STANZA_ONLY_ASSETS: Final = "stanza-only-assets"
_NOMINAL_PROFILE: Final = "local-nominal-capability.json"
_NOMINAL_PROFILE_MAX_BYTES: Final = 262_144
_EVENT_STATE_PROFILE: Final = "local-event-state-capability.json"
_EVENT_STATE_PROFILE_MAX_BYTES: Final = 262_144
_MENTION_PROFILE: Final = "local-source-mention-capability.json"
_MENTION_PROFILE_MAX_BYTES: Final = 8192
_SYNTAX_PROFILE: Final = "local-source-syntax-capability.json"
_SYNTAX_PROFILE_MAX_BYTES: Final = 262_144
_CLAUSE_PROFILE: Final = "local-source-clause-capability.json"
_CLAUSE_PROFILE_MAX_BYTES: Final = 262_144
_LITERAL_DATE_PROFILE: Final = "local-source-literal-date-capability.json"
_LITERAL_DATE_PROFILE_MAX_BYTES: Final = 8192
_NOMINAL_DATE_PROFILE: Final = "local-source-nominal-date-capability.json"
_NOMINAL_DATE_PROFILE_MAX_BYTES: Final = 262_144
_MODEL_SENTENCE_PROFILE: Final = "local-model-sentence.json"
_MODEL_SENTENCE_PROFILE_MAX_BYTES: Final = 262_144
_MODEL_SENTENCE_HISTORY: Final = "model-sentence-history-v1"
_PROFILE_DIGEST_FIELDS: Final = frozenset({
    "profile_manifest_digest",
    "semantic_contract_digest",
    "component_fingerprint_digest",
    "prompt_schema_digest",
    "predicate_catalog_digest",
    "egress_policy_digest",
})
_SIDECAR_FIELDS: Final = frozenset({
    "schema_id",
    "schema_version",
    "installation_id",
    "hermes_home_digest",
    "profile_selection",
    "local_level2_enabled",
    "authorization",
    "sidecar_digest",
})
_AUTHORIZATION_FIELDS: Final = frozenset({
    "schema_id",
    "schema_version",
    "authority_kind",
    "execution_class",
    "profile_id",
    "profile_version",
    "model_id",
    *_PROFILE_DIGEST_FIELDS,
    "installation_principal_digest",
    "hermes_home_digest",
    "issued_at",
    "expires_at",
    "operator_acknowledgement",
    "authorization_digest",
})


class LocalLevel2AuthorityError(ValueError):
    """A local-Level-2 record is unavailable or violates its closed contract."""


@dataclass(frozen=True)
class LocalLevel2Status:
    """Safe operator-facing authority state; it intentionally contains no secret."""

    available: bool
    reason: str | None
    authority: str | None
    profile: str | None
    model: str | None
    expires_at: str | None
    sidecar_digest: str | None
    production_certified: bool

    def as_json(self) -> str:
        return _canonical_json({
            "available": self.available,
            "authority": self.authority,
            "expires_at": self.expires_at,
            "model": self.model,
            "not_production_certified": not self.production_certified,
            "profile": self.profile,
            "reason": self.reason,
            "sidecar_digest": self.sidecar_digest,
        }).decode("ascii")


def authorize_local_level2(*, hermes_home: Path, now: datetime | None = None) -> LocalLevel2Status:
    """Atomically create the one bounded local authorization for this home."""
    profile_digests = _registered_profile_digests()
    try:
        return _authorize_local_level2_with_profile(
            hermes_home=hermes_home,
            now=now,
            profile_digests=profile_digests,
        )
    except OSError as error:
        raise LocalLevel2AuthorityError("local Level 2 authority storage is unavailable") from error


def authorize_local_structured_tool(*, hermes_home: Path, now: datetime | None = None) -> dict[str, object]:
    """Authorize only the no-egress structured-fact operation for one verified installation."""
    issued = _utc_now(now)
    home = _canonical_home(hermes_home)
    sidecar = load_local_level2_authority(hermes_home=home, now=issued)
    authorization = sidecar.get("authorization")
    if not isinstance(authorization, Mapping):
        raise LocalLevel2AuthorityError("structured tool bootstrap binding is invalid")
    manifest_digest = authorization.get("profile_manifest_digest")
    if not isinstance(manifest_digest, str):
        raise LocalLevel2AuthorityError("structured tool bootstrap binding is invalid")
    body = {
        "schema_id": _STRUCTURED_TOOL_SCHEMA, "schema_version": 1,
        "installation_id": sidecar["installation_id"], "hermes_home_digest": sidecar["hermes_home_digest"],
        "bootstrap_sidecar_digest": sidecar["sidecar_digest"], "profile_selection": sidecar["profile_selection"],
        "profile_manifest_digest": manifest_digest,
        "issued_at": _format_time(issued), "expires_at": _format_time(issued + _AUTHORIZATION_LIFETIME),
        "operator_acknowledgement": _STRUCTURED_TOOL_ACK,
    }
    body["authorization_digest"] = _digest(_STRUCTURED_TOOL_DOMAIN, body)
    _atomic_write(home / "memorii" / "local-structured-tool.json", _canonical_json(body) + b"\n")
    return load_local_structured_tool_authority(hermes_home=home, now=issued)


def load_local_structured_tool_authority(*, hermes_home: Path, now: datetime | None = None) -> dict[str, object]:
    value = _parse_canonical_sidecar(_canonical_home(hermes_home) / "memorii" / "local-structured-tool.json")
    sidecar = load_local_level2_authority(hermes_home=hermes_home, now=now)
    _exact_fields(value, _STRUCTURED_TOOL_FIELDS, "structured tool authorization")
    if value.get("schema_id") != _STRUCTURED_TOOL_SCHEMA or value.get("schema_version") != 1 or value.get("operator_acknowledgement") != _STRUCTURED_TOOL_ACK:
        raise LocalLevel2AuthorityError("structured tool authorization is invalid")
    for key in ("installation_id", "hermes_home_digest", "profile_selection"):
        if value.get(key) != sidecar.get(key):
            raise LocalLevel2AuthorityError("structured tool bootstrap binding is invalid")
    if value.get("bootstrap_sidecar_digest") != sidecar.get("sidecar_digest"):
        raise LocalLevel2AuthorityError("structured tool bootstrap binding is invalid")
    authorization = sidecar.get("authorization")
    if not isinstance(authorization, Mapping):
        raise LocalLevel2AuthorityError("structured tool bootstrap binding is invalid")
    if value.get("profile_manifest_digest") != authorization.get("profile_manifest_digest") or not secrets.compare_digest(_string(value.get("authorization_digest"), "authorization_digest"), _digest(_STRUCTURED_TOOL_DOMAIN, _without(value, "authorization_digest"))):
        raise LocalLevel2AuthorityError("structured tool authorization is invalid")
    if _utc_now(now) >= _parse_time(value.get("expires_at"), "expires_at"):
        raise LocalLevel2AuthorityError("structured tool authorization is expired")
    return value


def authorize_local_luna_stanza(
    *,
    hermes_home: Path,
    model_release_sha256: str,
    model: str = DEFAULT_LUNA_MODEL,
    stanza_assets: LunaStanzaAssetInventory | None = None,
    spanish_stanza_assets: LunaStanzaSpanishAssetInventory | None = None,
    now: datetime | None = None,
) -> VerifiedLunaStanzaProfile:
    """Publish one private owner opt-in after verifying the staged asset bytes."""
    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            base = _private_luna_stanza_base_consent(home=home, now=now)
            authorization = LunaStanzaProfileAuthorization.issue(
                installation_id=_string(base["installation_id"], "installation_id"),
                bootstrap_sidecar_digest=_string(base["sidecar_digest"], "sidecar_digest"),
                model_release_sha256=model_release_sha256,
                model=model,
                stanza_assets=stanza_assets if stanza_assets is not None else LunaStanzaAssetInventory.pinned(),
                spanish_stanza_assets=spanish_stanza_assets,
            )
            verified = _verify_local_luna_stanza_profile(home=home, base=base, authorization=authorization)
            _atomic_write(
                home / "memorii" / _LUNA_STANZA_PROFILE,
                _canonical_json(authorization.model_dump(mode="json")) + b"\n",
            )
            return verified
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local Luna/Stanza profile authorization is unavailable") from error


def select_local_open_graph_profile(
    *, hermes_home: Path, model: str, model_release_sha256: str,
    language_packs: tuple[OpenGraphStanzaPack, ...], now: datetime | None = None,
) -> OpenGraphProfileSelection:
    """Verify a requested selection without persisting an unusable capability."""
    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            base = _private_luna_stanza_base_consent(home=home, now=now)
            selection = OpenGraphProfileSelection.issue(
                installation_id=_string(base["installation_id"], "installation_id"),
                bootstrap_sidecar_digest=_string(base["sidecar_digest"], "sidecar_digest"),
                model=model, model_release_sha256=model_release_sha256, language_packs=language_packs,
            )
            selection.verify_inputs(
                installation_id=_string(base["installation_id"], "installation_id"),
                bootstrap_sidecar_digest=_string(base["sidecar_digest"], "sidecar_digest"),
                asset_root=home / "memorii" / _OPEN_GRAPH_ASSETS,
            )
            require_open_graph_qualifier(selection)
            # Never persist a selection until the qualified capability is
            # connected through the normal host, writer and replay paths.
            raise LocalLevel2AuthorityError("open graph extraction runtime is not installed")
        except OpenGraphQualifierUnavailable as error:
            raise LocalLevel2AuthorityError("open graph independent qualifier is unavailable") from error
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local open graph profile selection is unavailable") from error


def load_local_open_graph_profile(
    *, hermes_home: Path, now: datetime | None = None,
) -> OpenGraphProfileSelection | OpenGraphProfileSelectionV2 | None:
    """Load and reverify an explicit open selection, without activating it."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(
                home / "memorii" / _OPEN_GRAPH_PROFILE, limit=_OPEN_GRAPH_PROFILE_MAX_BYTES + 1,
            )
        except FileNotFoundError:
            return None
        if len(payload) > _OPEN_GRAPH_PROFILE_MAX_BYTES:
            raise ValueError("open graph profile exceeds its size limit")
        decoded = _decode_canonical_sidecar(payload)
        if decoded.get("schema_version") == 2:
            selection = OpenGraphProfileSelectionV2.model_validate(decoded)
        else:
            selection = OpenGraphProfileSelection.model_validate(decoded)
        if _canonical_json(selection.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("open graph profile is not canonical")
        base = _private_luna_stanza_base_consent(home=home, now=now)
        selection.verify_inputs(
            installation_id=_string(base["installation_id"], "installation_id"),
            bootstrap_sidecar_digest=_string(base["sidecar_digest"], "sidecar_digest"),
            asset_root=home / "memorii" / _OPEN_GRAPH_ASSETS,
        )
        return selection
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local open graph profile selection is unavailable") from error


def load_local_stanza_only_profile(
    *, hermes_home: Path, now: datetime | None = None,
) -> StanzaOnlyProfileSelectionV1 | None:
    """Reverify the private Stanza-only selection under current owner consent."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(home / "memorii" / _STANZA_ONLY_PROFILE,
                                        limit=_OPEN_GRAPH_PROFILE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(payload) > _OPEN_GRAPH_PROFILE_MAX_BYTES:
            raise ValueError("Stanza-only profile exceeds its size limit")
        selection = StanzaOnlyProfileSelectionV1.model_validate(_decode_canonical_sidecar(payload))
        if _canonical_json(selection.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("Stanza-only profile is not canonical")
        base = _private_luna_stanza_base_consent(home=home, now=now)
        selection.verify_inputs(installation_id=_string(base["installation_id"], "installation_id"),
            bootstrap_sidecar_digest=_string(base["sidecar_digest"], "sidecar_digest"),
            asset_root=home / "memorii" / _STANZA_ONLY_ASSETS)
        return selection
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local Stanza-only profile selection is unavailable") from error


def select_local_stanza_only_profile(
    *, hermes_home: Path, model: str, model_release_sha256: str,
    language_model: OpenGraphAsset, language_runtime_version: str,
    minimum_probability_ppm: int, minimum_margin_ppm: int,
    stanza_packs: tuple[OpenGraphStanzaPack, ...], now: datetime | None = None,
) -> StanzaOnlyProfileSelectionV1:
    """Select source-only candidates after validating owner consent and local assets."""
    from memorii.core.semantic_ingestion.source_language_detection import FastTextSourceLanguageDetector

    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            base = _private_luna_stanza_base_consent(home=home, now=now)
            installation_id = _string(base["installation_id"], "installation_id")
            sidecar_digest = _string(base["sidecar_digest"], "sidecar_digest")
            selection = StanzaOnlyProfileSelectionV1.issue(installation_id=installation_id,
                bootstrap_sidecar_digest=sidecar_digest, model=model, model_release_sha256=model_release_sha256,
                language_model=language_model, language_runtime_version=language_runtime_version,
                minimum_probability_ppm=minimum_probability_ppm, minimum_margin_ppm=minimum_margin_ppm,
                stanza_packs=stanza_packs)
            root = home / "memorii" / _STANZA_ONLY_ASSETS
            selection.verify_inputs(installation_id=installation_id, bootstrap_sidecar_digest=sidecar_digest,
                                    asset_root=root)
            FastTextSourceLanguageDetector.from_local_model(model_path=root / language_model.relative_path,
                model_sha256=language_model.sha256, expected_fasttext_version=language_runtime_version,
                minimum_probability_ppm=minimum_probability_ppm, minimum_margin_ppm=minimum_margin_ppm)
            _atomic_write(home / "memorii" / _STANZA_ONLY_PROFILE,
                          _canonical_json(selection.model_dump(mode="json")) + b"\n")
            return selection
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local Stanza-only profile selection is unavailable") from error


def local_stanza_only_profile_is_current(
    *, hermes_home: Path, selection: StanzaOnlyProfileSelectionV1, now: datetime | None = None,
) -> bool:
    """Recheck selected owner authority without reopening loaded analyzer weights.

    Profile loading validates the assets, and each Stanza pipeline validates its
    files again when it is first loaded. Later calls compare the exact private
    selection and current owner consent rather than rehashing model files.
    """
    home = _canonical_home(hermes_home)
    try:
        payload = read_private_file(home / "memorii" / _STANZA_ONLY_PROFILE,
                                    limit=_OPEN_GRAPH_PROFILE_MAX_BYTES + 1)
        if payload != _canonical_json(selection.model_dump(mode="json")) + b"\n":
            return False
        base = _private_luna_stanza_base_consent(home=home, now=now)
        return (base.get("installation_id"), base.get("sidecar_digest")) == (
            selection.installation_id, selection.bootstrap_sidecar_digest,
        )
    except (OSError, ValueError, LinguisticAdapterUnavailable):
        return False


def select_local_open_graph_profile_v2(
    *, hermes_home: Path, model: str, model_release_sha256: str,
    language_model: OpenGraphAsset, language_runtime_version: str,
    minimum_probability_ppm: int, minimum_margin_ppm: int,
    language_pairs: tuple[OpenGraphLanguagePair, ...], now: datetime | None = None,
) -> OpenGraphProfileSelectionV2:
    """Reject new dual-analyzer selections while keeping historical readers."""
    raise LocalLevel2AuthorityError('spaCy-backed open graph selection has been retired')



def load_local_nominal_capability(
    *, hermes_home: Path, now: datetime | None = None,
) -> NominalCapabilitySelectionV1 | None:
    """Load the explicit installation-bound nominal sidecar, if selected."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(home / "memorii" / _NOMINAL_PROFILE, limit=_NOMINAL_PROFILE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(payload) > _NOMINAL_PROFILE_MAX_BYTES:
            raise ValueError("nominal capability selection exceeds its limit")
        value = NominalCapabilitySelectionV1.model_validate_json(payload)
        if _canonical_json(value.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("nominal capability selection is not canonical")
        base = load_local_open_graph_profile(hermes_home=home, now=now)
        if not isinstance(base, OpenGraphProfileSelectionV2):
            raise ValueError("nominal capability requires an active open graph V2 profile")
        value.verify_inputs(base_profile=base, asset_root=home / "memorii" / _OPEN_GRAPH_ASSETS)
        return value
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local nominal capability selection is unavailable") from error


def select_local_nominal_capability(
    *, hermes_home: Path, config: NominalCapabilityConfigV1, now: datetime | None = None,
) -> NominalCapabilitySelectionV1:
    """Reject new selections of the retired XLM-backed nominal capability."""
    raise LocalLevel2AuthorityError("the XLM nominal extraction option has been removed")


def local_nominal_capability_is_current(*, hermes_home: Path, selection: NominalCapabilitySelectionV1) -> bool:
    """Recheck selected nominal configuration, base profile and local assets."""
    try:
        return load_local_nominal_capability(hermes_home=hermes_home) == selection
    except LocalLevel2AuthorityError:
        return False


def load_local_event_state_capability(
    *, hermes_home: Path, now: datetime | None = None,
) -> SourceEventCapabilitySelection | None:
    """Load a source-event capability explicitly selected for this installation."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(home / "memorii" / _EVENT_STATE_PROFILE, limit=_EVENT_STATE_PROFILE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(payload) > _EVENT_STATE_PROFILE_MAX_BYTES:
            raise ValueError("event state selection exceeds its limit")
        value = SourceEventCapabilitySelection.model_validate_json(payload)
        if _canonical_json(value.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("event state selection is not canonical")
        base = load_local_open_graph_profile(hermes_home=home, now=now)
        if not isinstance(base, OpenGraphProfileSelectionV2):
            raise ValueError("event state capability requires an active open graph V2 profile")
        value.verify_base(base=base)
        return value
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local event state capability selection is unavailable") from error


def select_local_event_state_capability(
    *, hermes_home: Path, language_packs: tuple[EventLanguagePack, ...], now: datetime | None = None,
) -> SourceEventCapabilitySelection:
    """Select operator-provided language data without hardcoded domain labels."""
    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            base = load_local_open_graph_profile(hermes_home=home, now=now)
            if not isinstance(base, OpenGraphProfileSelectionV2):
                raise ValueError("event state capability requires an active open graph V2 profile")
            value = SourceEventCapabilitySelection.create(base_selection_digest=base.selection_digest,
                component_fingerprint=source_event_component_fingerprint(), language_packs=language_packs)
            value.verify_base(base=base)
            _atomic_write(home / "memorii" / _EVENT_STATE_PROFILE, _canonical_json(value.model_dump(mode="json")) + b"\n")
            return value
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local event state capability selection is unavailable") from error


def local_event_state_capability_is_current(*, hermes_home: Path, selection: SourceEventCapabilitySelection) -> bool:
    try:
        return load_local_event_state_capability(hermes_home=hermes_home) == selection
    except LocalLevel2AuthorityError:
        return False


def load_local_source_mention_capability(
    *, hermes_home: Path, now: datetime | None = None,
) -> SourceMentionCapabilitySelection | None:
    """Load a selected mention capability bound to the current open profile."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(home / "memorii" / _MENTION_PROFILE, limit=_MENTION_PROFILE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(payload) > _MENTION_PROFILE_MAX_BYTES:
            raise ValueError("source mention capability selection exceeds its limit")
        raw = json.loads(payload)
        if not isinstance(raw, dict):
            raise ValueError("source mention capability selection must be an object")
        selection_type = SourceMentionCapabilitySelectionV2 if raw.get("schema_version") == 2 else SourceMentionCapabilitySelection
        value = selection_type.model_validate_json(payload)
        if _canonical_json(value.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("source mention capability selection is not canonical")
        base = load_local_open_graph_profile(hermes_home=home, now=now)
        if not isinstance(base, OpenGraphProfileSelectionV2):
            raise ValueError("source mention capability requires an active open graph V2 profile")
        value.verify_base(base=base)
        return value
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local source mention capability selection is unavailable") from error


def select_local_source_mention_capability(
    *, hermes_home: Path, now: datetime | None = None,
    language_packs: tuple[SourceMentionLabelPackV1, ...] | None = None,
) -> SourceMentionCapabilitySelection:
    """Explicitly select source mentions without introducing a type catalog."""
    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            base = load_local_open_graph_profile(hermes_home=home, now=now)
            if not isinstance(base, OpenGraphProfileSelectionV2):
                raise ValueError("source mention capability requires an active open graph V2 profile")
            if language_packs is None:
                value = SourceMentionCapabilitySelection.create(base_selection_digest=base.selection_digest,
                    component_fingerprint=source_mention_component_fingerprint())
            else:
                value = SourceMentionCapabilitySelectionV2.create(base_selection_digest=base.selection_digest,
                    component_fingerprint=source_mention_component_fingerprint(), language_packs=language_packs)
            value.verify_base(base=base)
            _atomic_write(home / "memorii" / _MENTION_PROFILE, _canonical_json(value.model_dump(mode="json")) + b"\n")
            return value
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local source mention capability selection is unavailable") from error


def local_source_mention_capability_is_current(*, hermes_home: Path, selection: SourceMentionCapabilitySelection) -> bool:
    try:
        return load_local_source_mention_capability(hermes_home=hermes_home) == selection
    except LocalLevel2AuthorityError:
        return False


def load_local_source_syntax_capability(
    *, hermes_home: Path, now: datetime | None = None,
) -> SourceSyntaxCapabilitySelectionV1 | None:
    """Load a syntax capability bound to the selected source analyzers."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(home / "memorii" / _SYNTAX_PROFILE, limit=_SYNTAX_PROFILE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(payload) > _SYNTAX_PROFILE_MAX_BYTES:
            raise ValueError("source syntax capability selection exceeds its limit")
        value = SourceSyntaxCapabilitySelectionV1.model_validate_json(payload)
        if _canonical_json(value.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("source syntax capability selection is not canonical")
        mentions = load_local_source_mention_capability(hermes_home=home, now=now)
        base = load_local_open_graph_profile(hermes_home=home, now=now)
        if mentions is None or not isinstance(base, OpenGraphProfileSelectionV2):
            raise ValueError("source syntax capability requires selected source mentions")
        value.verify_base(mentions=mentions, base=base)
        return value
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local source syntax capability selection is unavailable") from error


def select_local_source_syntax_capability(
    *, hermes_home: Path, language_packs: tuple[SourceSyntaxPackV1, ...], now: datetime | None = None,
) -> SourceSyntaxCapabilitySelectionV1:
    """Select supplied grammatical evidence without selecting entity labels."""
    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            mentions = load_local_source_mention_capability(hermes_home=home, now=now)
            base = load_local_open_graph_profile(hermes_home=home, now=now)
            if mentions is None or not isinstance(base, OpenGraphProfileSelectionV2):
                raise ValueError("source syntax capability requires selected source mentions")
            value = SourceSyntaxCapabilitySelectionV1.create(
                base_mention_selection_digest=mentions.selection_digest,
                component_fingerprint=source_syntax_component_fingerprint(), language_packs=language_packs,
            )
            value.verify_base(mentions=mentions, base=base)
            _atomic_write(home / "memorii" / _SYNTAX_PROFILE, _canonical_json(value.model_dump(mode="json")) + b"\n")
            return value
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local source syntax capability selection is unavailable") from error


def local_source_syntax_capability_is_current(*, hermes_home: Path, selection: SourceSyntaxCapabilitySelectionV1) -> bool:
    try:
        return load_local_source_syntax_capability(hermes_home=hermes_home) == selection
    except LocalLevel2AuthorityError:
        return False


def load_local_source_clause_capability(
    *, hermes_home: Path, now: datetime | None = None,
) -> SourceClauseSelectionV1 | None:
    """Load selected clause evidence against the current open graph profile."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(home / "memorii" / _CLAUSE_PROFILE, limit=_CLAUSE_PROFILE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(payload) > _CLAUSE_PROFILE_MAX_BYTES:
            raise ValueError("source clause selection exceeds its limit")
        value = SourceClauseSelectionV1.model_validate_json(payload)
        if _canonical_json(value.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("source clause selection is not canonical")
        base = load_local_open_graph_profile(hermes_home=home, now=now)
        if not isinstance(base, OpenGraphProfileSelectionV2):
            raise ValueError("source clause capability requires an active open graph V2 profile")
        value.verify_base(base.selection_digest)
        if not {pack.language for pack in value.language_packs}.issubset({pair.language for pair in base.language_pairs}):
            raise ValueError("source clause language is absent from the open profile")
        return value
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local source clause capability selection is unavailable") from error


def select_local_source_clause_capability(
    *, hermes_home: Path, language_packs: tuple[SourceClausePackV1, ...], now: datetime | None = None,
) -> SourceClauseSelectionV1:
    """Select source-bound clause policies without fixing semantic labels."""
    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            base = load_local_open_graph_profile(hermes_home=home, now=now)
            if not isinstance(base, OpenGraphProfileSelectionV2):
                raise ValueError("source clause capability requires an active open graph V2 profile")
            value = SourceClauseSelectionV1.create(base_selection_digest=base.selection_digest,
                component_fingerprint=source_clause_component_fingerprint(), language_packs=language_packs)
            value.verify_base(base.selection_digest)
            if not {pack.language for pack in value.language_packs}.issubset({pair.language for pair in base.language_pairs}):
                raise ValueError("source clause language is absent from the open profile")
            _atomic_write(home / "memorii" / _CLAUSE_PROFILE, _canonical_json(value.model_dump(mode="json")) + b"\n")
            return value
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local source clause capability selection is unavailable") from error


def local_source_clause_capability_is_current(*, hermes_home: Path, selection: SourceClauseSelectionV1) -> bool:
    try:
        return load_local_source_clause_capability(hermes_home=hermes_home) == selection
    except LocalLevel2AuthorityError:
        return False


def load_local_source_literal_date_capability(
    *, hermes_home: Path, now: datetime | None = None,
) -> SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2 | None:
    """Load selected exact-source date evidence against the current profile."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(home / "memorii" / _LITERAL_DATE_PROFILE,
                                        limit=_LITERAL_DATE_PROFILE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(payload) > _LITERAL_DATE_PROFILE_MAX_BYTES:
            raise ValueError("source date capability selection exceeds its limit")
        decoded = json.loads(payload)
        if not isinstance(decoded, dict) or type(decoded.get("schema_version")) is not int:
            raise ValueError("source date capability selection has an invalid version")
        version = decoded["schema_version"]
        if version == 1:
            value = SourceLiteralDateSelectionV1.model_validate_json(payload)
        elif version == 2:
            value = SourceLiteralDateSelectionV2.model_validate_json(payload)
        else:
            raise ValueError("source date capability selection version is unsupported")
        if _canonical_json(value.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("source date capability selection is not canonical")
        base = load_local_open_graph_profile(hermes_home=home, now=now)
        if not isinstance(base, OpenGraphProfileSelectionV2):
            raise ValueError("source date capability requires an active open graph V2 profile")
        value.verify_base(base.selection_digest)
        if isinstance(value, SourceLiteralDateSelectionV2) and not {
            pack.language for pack in value.language_packs
        }.issubset({pair.language for pair in base.language_pairs}):
            raise ValueError("source date role language is absent from the open profile")
        return value
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local source date capability selection is unavailable") from error


def select_local_source_literal_date_capability(
    *, hermes_home: Path, language_packs: tuple[SourceDateRolePackV1, ...] | None = None,
    now: datetime | None = None,
) -> SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2:
    """Explicitly select exact-source date evidence for the open profile."""
    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            base = load_local_open_graph_profile(hermes_home=home, now=now)
            if not isinstance(base, OpenGraphProfileSelectionV2):
                raise ValueError("source date capability requires an active open graph V2 profile")
            fields = {"base_selection_digest": base.selection_digest,
                      "component_fingerprint": source_literal_date_component_fingerprint()}
            if language_packs is None:
                value = SourceLiteralDateSelectionV1.create(**fields)
            else:
                value = SourceLiteralDateSelectionV2.create(**fields, language_packs=language_packs)
            value.verify_base(base.selection_digest)
            if isinstance(value, SourceLiteralDateSelectionV2) and not {
                pack.language for pack in value.language_packs
            }.issubset({pair.language for pair in base.language_pairs}):
                raise ValueError("source date role language is absent from the open profile")
            _atomic_write(home / "memorii" / _LITERAL_DATE_PROFILE, _canonical_json(value.model_dump(mode="json")) + b"\n")
            return value
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local source date capability selection is unavailable") from error


def local_source_literal_date_capability_is_current(
    *, hermes_home: Path, selection: SourceLiteralDateSelectionV1 | SourceLiteralDateSelectionV2,
) -> bool:
    try:
        return load_local_source_literal_date_capability(hermes_home=hermes_home) == selection
    except LocalLevel2AuthorityError:
        return False


def _verify_nominal_date_base(
    *, home: Path, value: SourceNominalDateSelectionV1, now: datetime | None,
) -> None:
    base = load_local_open_graph_profile(hermes_home=home, now=now)
    date = load_local_source_literal_date_capability(hermes_home=home, now=now)
    if not isinstance(base, OpenGraphProfileSelectionV2) or not isinstance(date, SourceLiteralDateSelectionV2):
        raise ValueError("nominal dates require selected open graph and date-role capabilities")
    value.verify_base(base.selection_digest)
    languages = {pack.language for pack in value.language_packs}
    if (not languages.issubset({pair.language for pair in base.language_pairs})
            or not languages.issubset({pack.language for pack in date.language_packs})):
        raise ValueError("nominal date languages require matching open graph and date-role packs")


def load_local_source_nominal_date_capability(
    *, hermes_home: Path, now: datetime | None = None,
) -> SourceNominalDateSelectionV1 | None:
    """Load source-bound nominal date policies against current selected packs."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(home / "memorii" / _NOMINAL_DATE_PROFILE,
                                        limit=_NOMINAL_DATE_PROFILE_MAX_BYTES + 1)
        except FileNotFoundError:
            return None
        if len(payload) > _NOMINAL_DATE_PROFILE_MAX_BYTES:
            raise ValueError("nominal date selection exceeds its limit")
        value = SourceNominalDateSelectionV1.model_validate_json(payload)
        if _canonical_json(value.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("nominal date selection is not canonical")
        _verify_nominal_date_base(home=home, value=value, now=now)
        return value
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local nominal date capability selection is unavailable") from error


def select_local_source_nominal_date_capability(
    *, hermes_home: Path, language_packs: tuple[NominalDatePackV1, ...], now: datetime | None = None,
) -> SourceNominalDateSelectionV1:
    """Select nominal date patterns without fixing domain-specific relations."""
    home = _canonical_home(hermes_home)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        try:
            base = load_local_open_graph_profile(hermes_home=home, now=now)
            if not isinstance(base, OpenGraphProfileSelectionV2):
                raise ValueError("nominal dates require a selected open graph V2 profile")
            value = SourceNominalDateSelectionV1.create(base_selection_digest=base.selection_digest,
                component_fingerprint=source_nominal_date_component_fingerprint(), language_packs=language_packs)
            _verify_nominal_date_base(home=home, value=value, now=now)
            _atomic_write(home / "memorii" / _NOMINAL_DATE_PROFILE, _canonical_json(value.model_dump(mode="json")) + b"\n")
            return value
        except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
            raise LocalLevel2AuthorityError("local nominal date capability selection is unavailable") from error


def local_source_nominal_date_capability_is_current(
    *, hermes_home: Path, selection: SourceNominalDateSelectionV1,
) -> bool:
    try:
        return load_local_source_nominal_date_capability(hermes_home=hermes_home) == selection
    except LocalLevel2AuthorityError:
        return False


def load_local_model_sentence_selection(
    *, hermes_home: Path, now: datetime | None = None,
) -> ModelSentenceSelection | None:
    """Load a sentence selection and reverify its current base and assets."""
    home = _canonical_home(hermes_home)
    try:
        try:
            payload = read_private_file(
                home / "memorii" / _MODEL_SENTENCE_PROFILE, limit=_MODEL_SENTENCE_PROFILE_MAX_BYTES + 1,
            )
        except FileNotFoundError:
            return None
        if len(payload) > _MODEL_SENTENCE_PROFILE_MAX_BYTES:
            raise ValueError("model sentence profile exceeds its size limit")
        selection = ModelSentenceSelection.model_validate_json(payload)
        if _canonical_json(selection.model_dump(mode="json")) + b"\n" != payload:
            raise ValueError("model sentence profile is not canonical")
        base = load_local_open_graph_profile(hermes_home=home, now=now)
        if not isinstance(base, OpenGraphProfileSelectionV2):
            raise ValueError("model sentence selection requires the selected open graph profile")
        selection.verify_inputs(
            base_selection_digest=base.selection_digest, asset_root=home / "memorii" / _OPEN_GRAPH_ASSETS,
        )
        return selection
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local model sentence selection is unavailable") from error


def select_local_model_sentence_selection(
    *, hermes_home: Path, selection: ModelSentenceSelection, now: datetime | None = None,
) -> ModelSentenceSelection:
    """Reject new SaT selections while keeping historical readers."""
    raise LocalLevel2AuthorityError('SaT/XLM sentence selection has been retired')


def archive_local_model_sentence_selection(
    *, hermes_home: Path, base: OpenGraphProfileSelectionV2, selection: ModelSentenceSelection,
    now: datetime | None = None,
) -> Path:
    """Snapshot the exact selected assets before a future configuration switch."""
    home = _canonical_home(hermes_home)
    root = home / "memorii" / _OPEN_GRAPH_ASSETS
    consent = _private_luna_stanza_base_consent(home=home, now=now)
    base = OpenGraphProfileSelectionV2.model_validate(base.model_dump(mode="python"))
    selection = ModelSentenceSelection.model_validate(selection.model_dump(mode="python"))
    if ((base.installation_id, base.bootstrap_sidecar_digest)
            != (_string(consent["installation_id"], "installation_id"), _string(consent["sidecar_digest"], "sidecar_digest"))
            or selection.base_selection_digest != base.selection_digest):
        raise ValueError("model archive selection does not bind current installation")
    history = home / "memorii" / _MODEL_SENTENCE_HISTORY
    history.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = history / base.selection_digest / selection.selection_digest
    if target.exists():
        load_archived_local_model_sentence_selection(
            hermes_home=home, base_digest=base.selection_digest, sentence_digest=selection.selection_digest,
            now=now,
        )
        return target
    base.verify_inputs(installation_id=base.installation_id, bootstrap_sidecar_digest=base.bootstrap_sidecar_digest,
                       asset_root=root)
    selection.verify_inputs(base_selection_digest=base.selection_digest, asset_root=root)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    paths = {base.language_model.relative_path, *(asset.relative_path for asset in selection.model_assets),
             *(asset.relative_path for asset in selection.tokenizer_assets)}
    for pair in base.language_pairs:
        paths.update(asset.relative_path for asset in (*pair.stanza.assets, *pair.spacy.assets))
    with tempfile.TemporaryDirectory(prefix=".selection-", dir=target.parent) as temporary:
        staging = Path(temporary)
        assets = staging / "assets"
        assets.mkdir(mode=0o700)
        for name in sorted(paths):
            source = root / name
            destination = assets / name
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with source.open("rb") as source_file, destination.open("xb") as destination_file:
                shutil.copyfileobj(source_file, destination_file, length=1024 * 1024)
                destination_file.flush()
                os.fsync(destination_file.fileno())
            destination.chmod(0o600)
        base.verify_inputs(installation_id=base.installation_id, bootstrap_sidecar_digest=base.bootstrap_sidecar_digest,
                           asset_root=assets)
        selection.verify_inputs(base_selection_digest=base.selection_digest, asset_root=assets)
        _atomic_write(staging / "open-profile.json", _canonical_json(base.model_dump(mode="json")) + b"\n")
        _atomic_write(staging / "sentence-profile.json", _canonical_json(selection.model_dump(mode="json")) + b"\n")
        os.rename(staging, target)
        _fsync_directory(target.parent)
    return target


def load_archived_local_model_sentence_selection(
    *, hermes_home: Path, base_digest: str, sentence_digest: str, now: datetime | None = None,
) -> tuple[OpenGraphProfileSelectionV2, ModelSentenceSelection, Path]:
    """Revalidate an immutable selection pair and its retained assets."""
    for digest in (base_digest, sentence_digest):
        if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError("archived model selection identity is invalid")
    home = _canonical_home(hermes_home)
    directory = home / "memorii" / _MODEL_SENTENCE_HISTORY / base_digest / sentence_digest
    base_payload = read_private_file(directory / "open-profile.json", limit=_OPEN_GRAPH_PROFILE_MAX_BYTES + 1)
    sentence_payload = read_private_file(directory / "sentence-profile.json", limit=_MODEL_SENTENCE_PROFILE_MAX_BYTES + 1)
    if len(base_payload) > _OPEN_GRAPH_PROFILE_MAX_BYTES or len(sentence_payload) > _MODEL_SENTENCE_PROFILE_MAX_BYTES:
        raise ValueError("archived model profile exceeds its limit")
    base = OpenGraphProfileSelectionV2.model_validate_json(base_payload)
    selection = ModelSentenceSelection.model_validate_json(sentence_payload)
    if (base.selection_digest, selection.selection_digest) != (base_digest, sentence_digest):
        raise ValueError("archived model selection identity differs")
    if (_canonical_json(base.model_dump(mode="json")) + b"\n" != base_payload
            or _canonical_json(selection.model_dump(mode="json")) + b"\n" != sentence_payload):
        raise ValueError("archived model selection is not canonical")
    assets = directory / "assets"
    consent = _private_luna_stanza_base_consent(home=home, now=now)
    base.verify_inputs(installation_id=_string(consent["installation_id"], "installation_id"),
                       bootstrap_sidecar_digest=_string(consent["sidecar_digest"], "sidecar_digest"), asset_root=assets)
    selection.verify_inputs(base_selection_digest=base.selection_digest, asset_root=assets)
    return base, selection, assets


def find_archived_local_model_sentence_selection(
    *, hermes_home: Path, base_digest: str, policy: SentenceSegmentationPolicy, now: datetime | None = None,
) -> tuple[OpenGraphProfileSelectionV2, ModelSentenceSelection, Path]:
    """Resolve exactly one retained selection by the persisted source policy."""
    if re.fullmatch(r"[0-9a-f]{64}", base_digest) is None:
        raise ValueError("archived open graph identity is invalid")
    expected = SentenceSegmentationPolicy.model_validate(policy.model_dump(mode="python"))
    root = _canonical_home(hermes_home) / "memorii" / _MODEL_SENTENCE_HISTORY / base_digest
    if root.is_symlink() or not root.is_dir():
        raise ValueError("archived model selections are unavailable")
    matches = []
    for entry in root.iterdir():
        if entry.is_symlink() or not entry.is_dir() or re.fullmatch(r"[0-9a-f]{64}", entry.name) is None:
            raise ValueError("archived model selection inventory is invalid")
        payload = read_private_file(entry / "sentence-profile.json", limit=_MODEL_SENTENCE_PROFILE_MAX_BYTES + 1)
        if len(payload) > _MODEL_SENTENCE_PROFILE_MAX_BYTES:
            raise ValueError("archived model profile exceeds its limit")
        candidate = ModelSentenceSelection.model_validate_json(payload)
        if candidate.policy == expected:
            matches.append(entry.name)
    if len(matches) != 1:
        raise ValueError("archived model policy is absent or ambiguous")
    return load_archived_local_model_sentence_selection(
        hermes_home=hermes_home, base_digest=base_digest, sentence_digest=matches[0], now=now,
    )


def local_model_sentence_selection_is_current(*, hermes_home: Path, selection: ModelSentenceSelection) -> bool:
    """Recheck the active model selection, its base profile and local assets."""
    try:
        return load_local_model_sentence_selection(hermes_home=hermes_home) == selection
    except LocalLevel2AuthorityError:
        return False


def select_local_model_sentence_profile(
    *, hermes_home: Path, base_selection: OpenGraphProfileSelectionV2,
    model_directory: str, tokenizer_directory: str, split_threshold_ppm: int,
    uncertainty_floor_ppm: int, max_parent_characters: int, max_sentence_characters: int,
    now: datetime | None = None,
) -> ModelSentenceSelection:
    """Reject new SaT model enrollment."""
    raise LocalLevel2AuthorityError('SaT/XLM sentence selection has been retired')


def load_local_luna_stanza_profile(
    *, hermes_home: Path, now: datetime | None = None,
) -> VerifiedLunaStanzaProfile | None:
    """Load an opt-in, returning None only when the profile file is absent."""
    home = _canonical_home(hermes_home)
    try:
        authorization = _read_local_luna_stanza_authorization(home)
        if authorization is None:
            return None
        base = _private_luna_stanza_base_consent(home=home, now=now)
        return _verify_local_luna_stanza_profile(home=home, base=base, authorization=authorization)
    except (OSError, ValueError, LinguisticAdapterUnavailable) as error:
        raise LocalLevel2AuthorityError("local Luna/Stanza profile authorization is unavailable") from error


def local_luna_stanza_profile_is_current(*, hermes_home: Path, profile: VerifiedLunaStanzaProfile) -> bool:
    """Re-read the explicitly selected owner opt-in under the caller's base consent check."""
    try:
        home = _canonical_home(hermes_home)
        if _read_local_luna_stanza_authorization(home) != profile.authorization:
            return False
        base = _read_bounded_private_sidecar(home / "memorii" / "local-level2.json")
        return (
            base.get("sidecar_digest") == profile.bootstrap_sidecar_digest
            and secrets.compare_digest(
                profile.bootstrap_sidecar_digest, _digest(_SIDECAR_DOMAIN, _without(base, "sidecar_digest"))
            )
        )
    except (OSError, ValueError):
        return False


def _read_local_luna_stanza_authorization(home: Path) -> LunaStanzaProfileAuthorization | None:
    root = home / "memorii"
    try:
        payload = read_private_file(root / _LUNA_STANZA_PROFILE, limit=_RETAINED_PROFILE_MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    if root.is_symlink() or len(payload) > _RETAINED_PROFILE_MAX_BYTES:
        raise LocalLevel2AuthorityError("local Luna/Stanza profile is not a bounded private file")
    authorization = LunaStanzaProfileAuthorization.model_validate(_decode_canonical_sidecar(payload))
    if _canonical_json(authorization.model_dump(mode="json")) + b"\n" != payload:
        raise LocalLevel2AuthorityError("local Luna/Stanza profile does not use its canonical wire format")
    return authorization


def _private_luna_stanza_base_consent(*, home: Path, now: datetime | None) -> dict[str, object]:
    root = home / "memorii"
    if root.is_symlink():
        raise LocalLevel2AuthorityError("local Luna/Stanza consent root is not a real directory")
    base = load_local_level2_authority(hermes_home=home, now=now)
    if _read_bounded_private_sidecar(root / "local-level2.json") != base:
        raise LocalLevel2AuthorityError("current private base consent does not match the Luna/Stanza installation")
    return base


def _read_bounded_private_sidecar(path: Path) -> dict[str, object]:
    payload = read_private_file(path, limit=_RETAINED_PROFILE_MAX_BYTES + 1)
    if len(payload) > _RETAINED_PROFILE_MAX_BYTES:
        raise LocalLevel2AuthorityError("private profile exceeds its size limit")
    return _decode_canonical_sidecar(payload)


def _verify_local_luna_stanza_profile(
    *, home: Path, base: Mapping[str, object], authorization: LunaStanzaProfileAuthorization,
) -> VerifiedLunaStanzaProfile:
    return VerifiedLunaStanzaProfile.verify(
        authorization=authorization,
        installation_id=_string(base["installation_id"], "installation_id"),
        bootstrap_sidecar_digest=_string(base["sidecar_digest"], "sidecar_digest"),
        asset_root=home / "memorii" / _LUNA_STANZA_ASSETS,
    )


def _authorize_local_level2_with_profile(
    *,
    hermes_home: Path,
    now: datetime | None,
    profile_digests: Mapping[str, str],
) -> LocalLevel2Status:
    home = _canonical_home(hermes_home)
    authority_root = home / "memorii"
    authority_root.mkdir(parents=True, exist_ok=True)
    with local_level2_consent_lease(hermes_home=home, exclusive=True):
        installation_id = _load_or_create_installation_id(authority_root / "installation-id")
        home_digest = _home_digest(home, installation_id)
        sidecar_path = authority_root / "local-level2.json"
        previous_issue = _verified_previous_consent_issue(
            sidecar_path, home=home, installation_id=installation_id,
        )
        issued_at = _utc_now(now)
        if previous_issue is not None and issued_at <= previous_issue:
            raise LocalLevel2AuthorityError("local Level 2 reissue requires a fresh authority clock")
        authorization = {
            "schema_id": _AUTHORIZATION_SCHEMA_ID,
            "schema_version": 1,
            "authority_kind": "local_level2_operator",
            "execution_class": "local_level2",
            "profile_id": _PROFILE_ID,
            "profile_version": _PROFILE_VERSION,
            "model_id": _MODEL_ID,
            **profile_digests,
            "installation_principal_digest": _installation_digest(installation_id),
            "hermes_home_digest": home_digest,
            "issued_at": _format_time(issued_at),
            "expires_at": _format_time(issued_at + _AUTHORIZATION_LIFETIME),
            "operator_acknowledgement": _ACKNOWLEDGEMENT,
        }
        authorization["authorization_digest"] = _digest(_AUTHORIZATION_DOMAIN, authorization)
        sidecar = {
            "schema_id": _SCHEMA_ID,
            "schema_version": 1,
            "installation_id": installation_id,
            "hermes_home_digest": home_digest,
            "profile_selection": _PROFILE_SELECTION,
            "local_level2_enabled": True,
            "authorization": authorization,
        }
        sidecar["sidecar_digest"] = _digest(_SIDECAR_DOMAIN, sidecar)
        _atomic_write(sidecar_path, _canonical_json(sidecar) + b"\n")
        verified = load_local_level2_authority(hermes_home=home, now=issued_at)
    return _status_from_sidecar(verified)


def _verified_previous_consent_issue(path: Path, *, home: Path, installation_id: str) -> datetime | None:
    from memorii.stores.sqlite.private_storage import read_private_file

    try:
        raw = read_private_file(path, limit=_RETAINED_PROFILE_MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(raw) > _RETAINED_PROFILE_MAX_BYTES:
        return None
    try:
        sidecar = _decode_canonical_sidecar(raw)
        authorization = _mapping(sidecar.get("authorization"), "authorization")
        issued_at = _parse_time(authorization.get("issued_at"), "issued_at")
        _validate_sidecar(sidecar, home=home, installation_id=installation_id, now=issued_at)
    except LocalLevel2AuthorityError:
        # The owner may repair a malformed sidecar or authorize an updated profile.
        return None
    return issued_at


def local_level2_consent_lease(
    *, hermes_home: Path, exclusive: bool, blocking: bool = True,
) -> AbstractContextManager[None]:
    """Serialize local consent replacement with protected stock reads."""
    lock_path = _canonical_home(hermes_home) / "memorii" / ".local-level2-consent.lock"
    return locked_file(lock_path, exclusive=exclusive, private=True, blocking=blocking)


def load_local_level2_authority(*, hermes_home: Path, now: datetime | None = None) -> dict[str, object]:
    """Load one exact sidecar or raise a closed authority-unavailable error."""
    try:
        home = _canonical_home(hermes_home)
        root = home / "memorii"
        installation_id = _read_installation_id(root / "installation-id")
        sidecar = _parse_canonical_sidecar(root / "local-level2.json")
        _validate_sidecar(sidecar, home=home, installation_id=installation_id, now=_utc_now(now))
        return sidecar
    except LocalLevel2AuthorityError:
        raise
    except OSError as error:
        raise LocalLevel2AuthorityError("local Level 2 authority storage is unavailable") from error


def load_retained_local_level2_authority(
    *, profile_file: Path, hermes_home: Path,
) -> tuple[dict[str, object], datetime]:
    """Read a historical profile candidate at issuance time for replay verification."""
    from memorii.stores.sqlite.private_storage import read_private_file

    try:
        payload = read_private_file(profile_file, limit=_RETAINED_PROFILE_MAX_BYTES + 1)
    except OSError as error:
        raise LocalLevel2AuthorityError("retained local Level 2 authority is unavailable") from error
    if len(payload) > _RETAINED_PROFILE_MAX_BYTES:
        raise LocalLevel2AuthorityError("retained local Level 2 authority exceeds its byte limit")
    sidecar = _decode_canonical_sidecar(payload)
    installation_id = _string(sidecar.get("installation_id"), "installation_id")
    if re.fullmatch(r"[0-9a-f]{64}", installation_id) is None:
        raise LocalLevel2AuthorityError("installation identity is invalid")
    authorization = _mapping(sidecar.get("authorization"), "authorization")
    issued_at = _parse_time(authorization.get("issued_at"), "issued_at")
    _validate_sidecar(sidecar, home=_canonical_home(hermes_home), installation_id=installation_id, now=issued_at)
    return sidecar, issued_at


def local_level2_status(*, hermes_home: Path, now: datetime | None = None) -> LocalLevel2Status:
    """Return an unavailable diagnostic rather than allowing status to activate anything."""
    try:
        sidecar = load_local_level2_authority(hermes_home=hermes_home, now=now)
    except LocalLevel2AuthorityError as error:
        return LocalLevel2Status(False, str(error), None, None, None, None, None, False)
    return _status_from_sidecar(sidecar)


def inspect_local_memory(*, hermes_home: Path) -> dict[str, object]:
    """Read the installed memory plane without constructing a runtime or calling a model."""
    installation_root = _canonical_home(hermes_home) / "memorii"
    storage_root = installation_root / "memory-plane"
    managed_control = installation_root / "control" / "control.sqlite3"
    if managed_control.is_file():
        # Managed installation: verified read-only inspection of the selected
        # partition; missing or invalid state fails closed and never
        # initializes anything.
        administration, plane = open_managed_partition(installation_root)
        try:
            write_revision, records = plane.read_write_snapshot()
            return _inspection_summary(
                storage_root=administration.partition_path().parent,
                write_revision=write_revision,
                records=records,
            )
        finally:
            administration.close()
    records_path = storage_root / "memory_records.jsonl"
    if not records_path.is_file():
        raise LocalLevel2AuthorityError(f"Memorii data was not found at {records_path}")
    plane = MemoryPlaneService(record_store=JsonlMemoryPlaneStore(storage_root))
    write_revision, records = plane.read_write_snapshot()
    return _inspection_summary(storage_root=storage_root, write_revision=write_revision, records=records)


def _inspection_summary(
    *,
    storage_root: Path,
    write_revision: int,
    records: tuple[CanonicalMemoryRecord, ...],
) -> dict[str, object]:
    source_kinds = Counter(record.source_kind for record in records)
    graph_members = tuple(
        record
        for record in records
        if record.source_kind == "semantic_ingestion_bootstrap_graph_v3_member"
    )
    graph_kinds: Counter[str] = Counter()
    terminal_outcomes: Counter[str] = Counter()
    for record in graph_members:
        member = record.content.get("member")
        kind = member.get("kind") if isinstance(member, dict) else None
        graph_kinds[kind if isinstance(kind, str) else "unknown"] += 1
        if kind != "bootstrap_graph_canonical_source_result":
            continue
        try:
            from memorii.core.semantic_ingestion.contracts import (
                BootstrapGraphCanonicalSourceResultV3,
                BootstrapGraphPlanAtomicMemberV3,
                decode_semantic_contract,
            )

            atomic_member = BootstrapGraphPlanAtomicMemberV3.model_validate(
                member, strict=False
            )
            result = decode_semantic_contract(
                atomic_member.canonical_payload,
                BootstrapGraphCanonicalSourceResultV3,
            )
            terminal_outcomes[result.canonical_source_result.final_status] += 1
        except (TypeError, ValueError):
            terminal_outcomes["unknown"] += 1
    return {
        "captured_source_count": source_kinds["semantic_ingestion_source"],
        "graph_record_count": len(graph_members),
        "graph_record_counts_by_kind": dict(sorted(graph_kinds.items())),
        "graph_revision_delta_count": source_kinds[
            "semantic_ingestion_bootstrap_graph_v3_graph_revision_delta"
        ],
        "memory_plane_record_count": len(records),
        "observation_ledger_entry_count": source_kinds[
            "semantic_ingestion_observation_ledger_entry"
        ],
        "operation_terminal_counts_by_outcome": dict(sorted(terminal_outcomes.items())),
        "retrieval_visible_record_count": sum(
            record.visibility.value == "runtime_context" for record in records
        ),
        "runtime_context_projection_count": sum(
            record.content.get("runtime_context_projection_kind") == "bootstrap_v3_claim_assertion"
            for record in records
        ),
        "storage_root": str(storage_root),
        "write_revision": write_revision,
    }


def local_operator_id(installation_id: str) -> str:
    return "memorii:hermes:operator:" + hashlib.sha256(
        f"memorii.hermes.local-level2-operator.v1:{installation_id}".encode()
    ).hexdigest()


def local_catalog_management(*, hermes_home: Path, state: str | None = None) -> dict[str, object]:
    """Manage only the verified installation's persisted primary catalog."""
    from memorii.core.persistence.factory import select_persistent_memory_plane
    from memorii.core.semantic_ingestion.catalog_authority import AgentLocalCatalogAuthorityScope
    from memorii.core.semantic_ingestion.catalog_management import CatalogManagementRepository
    from memorii.stores.sqlite.darwin_acl import require_no_extended_acl
    from memorii.stores.sqlite.private_storage import read_private_file

    root = _canonical_home(hermes_home) / "memorii"
    root_stat = root.lstat()
    if (not stat.S_ISDIR(root_stat.st_mode) or root_stat.st_uid != os.geteuid()
            or root_stat.st_mode & 0o022):
        raise LocalLevel2AuthorityError("installation directory is not owner controlled")
    require_no_extended_acl(root)
    installation_raw = read_private_file(root / "installation-id", limit=66)
    if not re.fullmatch(rb"[0-9a-f]{64}\n", installation_raw):
        raise LocalLevel2AuthorityError("installation identity is invalid")
    installation_id = installation_raw[:-1].decode("ascii")
    raw = read_private_file(root / "local-operator-context.json", limit=4097)
    if len(raw) > 4096:
        raise LocalLevel2AuthorityError("local operator context is invalid")
    try:
        context = json.loads(raw, object_pairs_hook=_reject_duplicate_keys, parse_constant=_reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise LocalLevel2AuthorityError("local operator context is invalid") from exc
    if (not isinstance(context, dict) or set(context) != {
            "schema", "installation_id", "primary_agent_id", "raw_user_consistency_digest"}
            or context["schema"] != "memorii.hermes.local-operator-context.v1"
            or context["installation_id"] != installation_id
            or not isinstance(context["primary_agent_id"], str)
            or not re.fullmatch(r"(?:memorii:hermes:agent:[0-9a-f]{64}|memorii\.hermes\.agent\.absent\.v1)", context["primary_agent_id"])
            or not isinstance(context["raw_user_consistency_digest"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", context["raw_user_consistency_digest"])):
        raise LocalLevel2AuthorityError("local operator context is invalid")
    scope = AgentLocalCatalogAuthorityScope(principal_id=local_operator_id(installation_id),
                                             agent_id=context["primary_agent_id"])
    selection = select_persistent_memory_plane(root)
    try:
        repository = CatalogManagementRepository(selection.memory_plane,
            partition_id=f"local:{installation_id}", scope=scope)
        if state == "enabled":
            return repository.set_state("enabled")
        if state == "paused":
            return repository.set_state("paused")
        if state is not None:
            raise ValueError("invalid management state")
        return repository.status()
    finally:
        if selection.administration is not None:
            selection.administration.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage local Level 2 Hermes Memorii authority.")
    commands = parser.add_subparsers(dest="command", required=True)
    authorize = commands.add_parser("authorize-local-level2")
    authorize.add_argument("--hermes-home", type=Path, required=True)
    authorize.add_argument("--acknowledge-openai-egress", action="store_true")
    structured = commands.add_parser("authorize-local-structured-tool")
    structured.add_argument("--hermes-home", type=Path, required=True)
    structured.add_argument("--acknowledge-local-memory", action="store_true")
    luna_stanza = commands.add_parser("authorize-local-luna-stanza")
    luna_stanza.add_argument("--hermes-home", type=Path, required=True)
    luna_stanza.add_argument("--model-release-sha256", required=True)
    luna_stanza.add_argument("--model", default=DEFAULT_LUNA_MODEL)
    luna_stanza.add_argument("--stanza-inventory", type=Path)
    luna_stanza.add_argument("--include-spanish", action="store_true")
    luna_stanza.add_argument("--acknowledge-luna-egress-and-stanza-memory", action="store_true")
    open_graph = commands.add_parser("select-open-graph", help="Select a verified local open-graph language profile")
    open_graph.add_argument("--hermes-home", type=Path, required=True)
    open_graph.add_argument("--config", type=Path, required=True)
    open_graph.add_argument("--assets", type=Path, required=True)
    open_graph.add_argument("--model", required=True)
    open_graph.add_argument("--model-release-sha256", required=True,
                            help="Operator-supplied provider model identity digest; not verified by Memorii")
    stanza_only = commands.add_parser("select-stanza-only", help="Select unverified Stanza-only source candidates")
    stanza_only.add_argument("--hermes-home", type=Path, required=True)
    stanza_only.add_argument("--config", type=Path, required=True)
    stanza_only.add_argument("--assets", type=Path, required=True)
    stanza_only.add_argument("--model", required=True)
    stanza_only.add_argument("--model-release-sha256", required=True,
                             help="Operator-supplied provider model identity digest")
    sentence = commands.add_parser("select-model-sentence")
    sentence.add_argument("--hermes-home", type=Path, required=True)
    sentence.add_argument("--model-directory", required=True)
    sentence.add_argument("--tokenizer-directory", required=True)
    sentence.add_argument("--split-threshold-ppm", type=int, required=True)
    sentence.add_argument("--uncertainty-floor-ppm", type=int, required=True)
    sentence.add_argument("--max-parent-characters", type=int, required=True)
    sentence.add_argument("--max-sentence-characters", type=int, required=True)
    commands.add_parser("nominal-capability-schema")
    nominal = commands.add_parser("select-nominal-capability")
    nominal.add_argument("--hermes-home", type=Path, required=True)
    nominal.add_argument("--config", type=Path, required=True)
    revoke = commands.add_parser("revoke-local-structured-grant")
    revoke.add_argument("--hermes-home", type=Path, required=True)
    revoke.add_argument("--grant-kind", choices=("source", "fact", "catalog_visibility"), required=True)
    status = commands.add_parser("status")
    status.add_argument("--hermes-home", type=Path, required=True)
    inspect = commands.add_parser("inspect")
    inspect.add_argument("--hermes-home", type=Path, required=True)
    for name in ("enable-local-catalog-management", "pause-local-catalog-management", "catalog-management-status"):
        command = commands.add_parser(name)
        command.add_argument("--hermes-home", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "select-stanza-only":
        from memorii.integrations.open_graph_setup import select_configured_stanza_only_profile

        try:
            selection = select_configured_stanza_only_profile(hermes_home=args.hermes_home,
                config_path=args.config, assets=args.assets, model=args.model,
                model_release_sha256=args.model_release_sha256)
        except (OSError, ValueError, LocalLevel2AuthorityError) as error:
            print(_canonical_json({"available": False, "reason": str(error)}).decode("ascii"))
            return 1
        print(_canonical_json({"available": True, "selection_digest": selection.selection_digest,
            "model": selection.model, "model_identity": "operator_supplied",
            "languages": [pack.language for pack in selection.stanza_packs],
            "status": "unverified_candidates"}).decode("ascii"))
        return 0
    if args.command == "select-open-graph":
        from memorii.integrations.open_graph_setup import select_configured_open_graph_profile

        try:
            selection = select_configured_open_graph_profile(hermes_home=args.hermes_home, config_path=args.config,
                assets=args.assets, model=args.model, model_release_sha256=args.model_release_sha256)
        except (OSError, ValueError, LocalLevel2AuthorityError) as error:
            print(_canonical_json({"available": False, "reason": str(error)}).decode("ascii"))
            return 1
        print(_canonical_json({"available": True, "selection_digest": selection.selection_digest,
            "model": selection.model, "model_identity": "operator_supplied",
            "languages": [pair.language for pair in selection.language_pairs]}).decode("ascii"))
        return 0
    if args.command == "nominal-capability-schema":
        print(_canonical_json(NominalCapabilityConfigV1.model_json_schema()).decode("ascii"))
        return 0
    if args.command == "select-nominal-capability":
        try:
            payload = args.config.read_bytes()
            if len(payload) > _NOMINAL_PROFILE_MAX_BYTES:
                raise ValueError("nominal configuration exceeds its size limit")
            json.loads(payload, object_pairs_hook=_reject_duplicate_keys, parse_constant=_reject_constant)
            config = NominalCapabilityConfigV1.model_validate_json(payload)
            selection = select_local_nominal_capability(hermes_home=args.hermes_home, config=config)
            print(_canonical_json({"selected": True, "active": False, "status": "pending_runtime_integration",
                                   "selection_digest": selection.selection_digest}).decode("ascii"))
            return 0
        except (OSError, ValueError, LocalLevel2AuthorityError) as error:
            print(_canonical_json({"available": False, "reason": str(error)}).decode("ascii"))
            return 1
    if args.command == "select-model-sentence":
        try:
            base = load_local_open_graph_profile(hermes_home=args.hermes_home)
            if not isinstance(base, OpenGraphProfileSelectionV2):
                raise LocalLevel2AuthorityError("model sentence selection requires an open graph V2 profile")
            selection = select_local_model_sentence_profile(
                hermes_home=args.hermes_home, base_selection=base,
                model_directory=args.model_directory, tokenizer_directory=args.tokenizer_directory,
                split_threshold_ppm=args.split_threshold_ppm, uncertainty_floor_ppm=args.uncertainty_floor_ppm,
                max_parent_characters=args.max_parent_characters, max_sentence_characters=args.max_sentence_characters,
            )
            print(_canonical_json({"available": True, "selection_digest": selection.selection_digest}).decode("ascii"))
            return 0
        except LocalLevel2AuthorityError as error:
            print(_canonical_json({"available": False, "reason": str(error)}).decode("ascii"))
            return 1
    if args.command in {"enable-local-catalog-management", "pause-local-catalog-management", "catalog-management-status"}:
        state = {"enable-local-catalog-management": "enabled", "pause-local-catalog-management": "paused", "catalog-management-status": None}[args.command]
        try:
            print(_canonical_json(local_catalog_management(hermes_home=args.hermes_home, state=state)).decode("ascii"))
            return 0
        except (OSError, RuntimeError, ValueError) as error:
            print(_canonical_json({"available": False, "reason": str(error)}).decode("ascii"))
            return 1
    if args.command == "authorize-local-level2":
        if not args.acknowledge_openai_egress:
            parser.error("authorize-local-level2 requires --acknowledge-openai-egress")
        try:
            result = authorize_local_level2(hermes_home=args.hermes_home)
        except LocalLevel2AuthorityError as error:
            result = LocalLevel2Status(False, str(error), None, None, None, None, None, False)
            print(result.as_json())
            return 1
    elif args.command == "authorize-local-structured-tool":
        if not args.acknowledge_local_memory:
            parser.error("authorize-local-structured-tool requires --acknowledge-local-memory")
        try:
            print(_canonical_json(authorize_local_structured_tool(hermes_home=args.hermes_home)).decode("ascii"))
            return 0
        except LocalLevel2AuthorityError as error:
            print(_canonical_json({"available": False, "reason": str(error)}).decode("ascii"))
            return 1
    elif args.command == "authorize-local-luna-stanza":
        if not args.acknowledge_luna_egress_and_stanza_memory:
            parser.error("authorize-local-luna-stanza requires --acknowledge-luna-egress-and-stanza-memory")
        try:
            inventory = None
            if args.stanza_inventory is not None:
                inventory = LunaStanzaAssetInventory.model_validate(_read_bounded_private_sidecar(args.stanza_inventory))
            verified = authorize_local_luna_stanza(
                hermes_home=args.hermes_home,
                model_release_sha256=args.model_release_sha256,
                model=args.model,
                stanza_assets=inventory,
                spanish_stanza_assets=LunaStanzaSpanishAssetInventory.pinned() if args.include_spanish else None,
            )
        except (OSError, ValueError):
            print(_canonical_json({"available": False, "reason": "local Luna/Stanza authorization is unavailable"}).decode("ascii"))
            return 1
        print(_canonical_json({"available": True, "profile_digest": verified.profile_digest}).decode("ascii"))
        return 0
    elif args.command == "revoke-local-structured-grant":
        try:
            from memorii.integrations.hermes_factory import revoke_local_level2_structured_grant

            revoke_local_level2_structured_grant(
                context=SimpleNamespace(
                    storage_root=args.hermes_home / "memorii",
                    hermes_home=args.hermes_home,
                    session_id="memorii:local-operator-revocation",
                    user_id=None,
                    agent_identity="profile:primary",
                    platform="cli",
                    agent_context="primary",
                    agent_workspace="hermes",
                    parent_session_id=None,
                ),
                grant_kind=args.grant_kind,
            )
            print(_canonical_json({"grant_kind": args.grant_kind, "status": "revoked"}).decode("ascii"))
            return 0
        except (LocalLevel2AuthorityError, OSError, RuntimeError, ValueError) as error:
            print(_canonical_json({"available": False, "reason": str(error)}).decode("ascii"))
            return 1
    elif args.command == "status":
        result = local_level2_status(hermes_home=args.hermes_home)
    else:
        try:
            print(json.dumps(inspect_local_memory(hermes_home=args.hermes_home), indent=2, sort_keys=True))
            return 0
        except LocalLevel2AuthorityError as error:
            print(_canonical_json({"available": False, "reason": str(error)}).decode("ascii"))
            return 1
    print(result.as_json())
    return 0


def _status_from_sidecar(sidecar: Mapping[str, object]) -> LocalLevel2Status:
    authorization = _mapping(sidecar["authorization"], "authorization")
    return LocalLevel2Status(
        available=True,
        reason=None,
        authority="local_level2",
        profile=_string(sidecar["profile_selection"], "profile_selection"),
        model=_string(authorization["model_id"], "model_id"),
        expires_at=_string(authorization["expires_at"], "expires_at"),
        sidecar_digest=_string(sidecar["sidecar_digest"], "sidecar_digest"),
        production_certified=False,
    )


def _validate_sidecar(sidecar: Mapping[str, object], *, home: Path, installation_id: str, now: datetime) -> None:
    _exact_fields(sidecar, _SIDECAR_FIELDS, "sidecar")
    if sidecar.get("schema_id") != _SCHEMA_ID or sidecar.get("schema_version") != 1:
        raise LocalLevel2AuthorityError("sidecar schema is unsupported")
    if sidecar.get("installation_id") != installation_id:
        raise LocalLevel2AuthorityError("sidecar installation binding is invalid")
    expected_home_digest = _home_digest(home, installation_id)
    if sidecar.get("hermes_home_digest") != expected_home_digest:
        raise LocalLevel2AuthorityError("sidecar Hermes-home binding is invalid")
    if sidecar.get("profile_selection") != _PROFILE_SELECTION or sidecar.get("local_level2_enabled") is not True:
        raise LocalLevel2AuthorityError("sidecar profile selection is invalid")
    sidecar_digest = _string(sidecar.get("sidecar_digest"), "sidecar_digest")
    if not secrets.compare_digest(sidecar_digest, _digest(_SIDECAR_DOMAIN, _without(sidecar, "sidecar_digest"))):
        raise LocalLevel2AuthorityError("sidecar digest is invalid")
    authorization = _mapping(sidecar.get("authorization"), "authorization")
    _exact_fields(authorization, _AUTHORIZATION_FIELDS, "authorization")
    expected = {
        "schema_id": _AUTHORIZATION_SCHEMA_ID,
        "schema_version": 1,
        "authority_kind": "local_level2_operator",
        "execution_class": "local_level2",
        "profile_id": _PROFILE_ID,
        "profile_version": _PROFILE_VERSION,
        "model_id": _MODEL_ID,
        "installation_principal_digest": _installation_digest(installation_id),
        "hermes_home_digest": expected_home_digest,
        "operator_acknowledgement": _ACKNOWLEDGEMENT,
    }
    expected.update(_registered_profile_digests())
    for field, value in expected.items():
        if authorization.get(field) != value:
            raise LocalLevel2AuthorityError(f"authorization {field} is invalid")
    authorization_digest = _string(authorization.get("authorization_digest"), "authorization_digest")
    if not secrets.compare_digest(
        authorization_digest,
        _digest(_AUTHORIZATION_DOMAIN, _without(authorization, "authorization_digest")),
    ):
        raise LocalLevel2AuthorityError("authorization digest is invalid")
    issued_at = _parse_time(authorization.get("issued_at"), "issued_at")
    expires_at = _parse_time(authorization.get("expires_at"), "expires_at")
    if expires_at != issued_at + _AUTHORIZATION_LIFETIME:
        raise LocalLevel2AuthorityError("authorization expiry is invalid")
    if now >= expires_at:
        raise LocalLevel2AuthorityError("authorization is expired")


def _parse_canonical_sidecar(path: Path) -> dict[str, object]:
    try:
        payload = path.read_bytes()
    except FileNotFoundError as error:
        raise LocalLevel2AuthorityError("local Level 2 authority is absent") from error
    except OSError as error:
        raise LocalLevel2AuthorityError("local Level 2 authority storage is unavailable") from error
    return _decode_canonical_sidecar(payload)


def _decode_canonical_sidecar(payload: bytes) -> dict[str, object]:
    if not payload.endswith(b"\n"):
        raise LocalLevel2AuthorityError("sidecar is not canonical JSON")
    try:
        decoded = payload[:-1].decode("ascii")
        value = json.loads(decoded, object_pairs_hook=_reject_duplicate_keys, parse_constant=_reject_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, LocalLevel2AuthorityError) as error:
        raise LocalLevel2AuthorityError("sidecar is not canonical JSON") from error
    if not isinstance(value, dict) or _canonical_json(value) != payload[:-1]:
        raise LocalLevel2AuthorityError("sidecar is not canonical JSON")
    return cast(dict[str, object], value)


def _load_or_create_installation_id(path: Path) -> str:
    if path.exists():
        return _read_installation_id(path)
    installation_id = secrets.token_hex(32)
    try:
        _atomic_write(path, (installation_id + "\n").encode("ascii"), exclusive=True)
    except FileExistsError:
        return _read_installation_id(path)
    return installation_id


def _read_installation_id(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except FileNotFoundError as error:
        raise LocalLevel2AuthorityError("installation identity is absent") from error
    except OSError as error:
        raise LocalLevel2AuthorityError("local Level 2 authority storage is unavailable") from error
    if len(raw) != 65 or raw[-1:] != b"\n":
        raise LocalLevel2AuthorityError("installation identity is invalid")
    try:
        installation_id = raw[:-1].decode("ascii")
    except UnicodeDecodeError as error:
        raise LocalLevel2AuthorityError("installation identity is invalid") from error
    if len(installation_id) != 64 or any(character not in "0123456789abcdef" for character in installation_id):
        raise LocalLevel2AuthorityError("installation identity is invalid")
    return installation_id


def _atomic_write(path: Path, payload: bytes, *, exclusive: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive:
        descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        temporary_path = Path(temporary_name)
        try:
            _write_and_sync(descriptor, payload)
            os.close(descriptor)
            descriptor = -1
            # A hard link publishes only if the final path is absent.  The
            # active identity is therefore never exposed as a partial file.
            os.link(temporary_path, path)
            _fsync_directory(path.parent)
        finally:
            if descriptor >= 0:
                os.close(descriptor)
            temporary_path.unlink(missing_ok=True)
        return
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        _write_and_sync(descriptor, payload)
        os.close(descriptor)
        descriptor = -1
        os.replace(temporary_path, path)
        _fsync_directory(path.parent)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _write_and_sync(descriptor: int, payload: bytes) -> None:
    offset = 0
    while offset < len(payload):
        written = os.write(descriptor, payload[offset:])
        if written <= 0:
            raise OSError("short atomic authority write")
        offset += written
    os.fsync(descriptor)


def _fsync_directory(path: Path) -> None:
    if os.name == "nt":
        return
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _canonical_home(path: Path) -> Path:
    return path.expanduser().resolve(strict=False)


def _utc_now(now: datetime | None) -> datetime:
    value = now if now is not None else datetime.now(UTC)
    if value.tzinfo is None or value.utcoffset() is None:
        raise LocalLevel2AuthorityError("authority clock must be timezone-aware")
    return value.astimezone(UTC)


def _format_time(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _parse_time(value: object, field: str) -> datetime:
    text = _string(value, field)
    if not text.endswith("Z"):
        raise LocalLevel2AuthorityError(f"authorization {field} is invalid")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as error:
        raise LocalLevel2AuthorityError(f"authorization {field} is invalid") from error
    if _format_time(parsed) != text:
        raise LocalLevel2AuthorityError(f"authorization {field} is invalid")
    return parsed


def _canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _digest(domain: bytes, value: Mapping[str, object]) -> str:
    return hashlib.sha256(domain + _canonical_json(value)).hexdigest()


def _registered_profile_digests() -> dict[str, str]:
    """Return digests computed from the exact installed profile bundle."""
    from memorii.core.semantic_ingestion.project_assertions_profile import (
        ProjectAssertionsProfileError,
        load_project_assertions_bundle,
    )

    try:
        return dict(load_project_assertions_bundle().profile_digests)
    except ProjectAssertionsProfileError as error:
        raise LocalLevel2AuthorityError("local Level 2 profile material is unavailable") from error


def _installation_digest(installation_id: str) -> str:
    return hashlib.sha256(_INSTALLATION_DOMAIN + installation_id.encode("ascii")).hexdigest()


def _home_digest(home: Path, installation_id: str) -> str:
    return hashlib.sha256(
        _HOME_DOMAIN + _canonical_home(home).as_posix().encode("utf-8") + b"\0" + installation_id.encode("ascii")
    ).hexdigest()


def _without(value: Mapping[str, object], field: str) -> dict[str, object]:
    return {key: item for key, item in value.items() if key != field}


def _exact_fields(value: Mapping[str, object], expected: frozenset[str], label: str) -> None:
    if set(value) != expected:
        raise LocalLevel2AuthorityError(f"{label} fields are invalid")


def _mapping(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise LocalLevel2AuthorityError(f"{field} is invalid")
    return cast(Mapping[str, object], value)


def _string(value: object, field: str) -> str:
    if not isinstance(value, str):
        raise LocalLevel2AuthorityError(f"{field} is invalid")
    return value


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise LocalLevel2AuthorityError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_: str) -> NoReturn:
    raise LocalLevel2AuthorityError("non-finite JSON value")


__all__ = [
    "LocalLevel2AuthorityError",
    "LocalLevel2Status",
    "authorize_local_level2",
    "archive_local_model_sentence_selection",
    "find_archived_local_model_sentence_selection",
    "load_archived_local_model_sentence_selection",
    "load_local_level2_authority",
    "local_level2_status",
    "load_local_open_graph_profile",
    "load_local_stanza_only_profile",
    "local_stanza_only_profile_is_current",
    "load_local_model_sentence_selection",
    "load_local_nominal_capability",
    "load_local_source_mention_capability",
    "load_local_source_clause_capability",
    "load_local_source_literal_date_capability",
    "load_local_source_nominal_date_capability",
    "load_local_source_syntax_capability",
    "local_nominal_capability_is_current",
    "local_source_mention_capability_is_current",
    "local_source_clause_capability_is_current",
    "local_source_literal_date_capability_is_current",
    "local_source_nominal_date_capability_is_current",
    "local_source_syntax_capability_is_current",
    "local_model_sentence_selection_is_current",
    "main",
    "select_local_open_graph_profile_v2",
    "select_local_stanza_only_profile",
    "select_local_model_sentence_profile",
    "select_local_model_sentence_selection",
    "select_local_nominal_capability",
    "select_local_source_mention_capability",
    "select_local_source_clause_capability",
    "select_local_source_literal_date_capability",
    "select_local_source_nominal_date_capability",
    "select_local_source_syntax_capability",
]

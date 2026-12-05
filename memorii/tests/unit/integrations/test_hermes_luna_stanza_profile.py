"""Owner-bound selection of the installed Luna and Stanza recovery profile."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from memorii.core.memory_evolution.ingestion_contracts import AuthenticatedSemanticEgressGovernance
from memorii.core.semantic_ingestion import luna_stanza_profile
from memorii.core.semantic_ingestion.luna_stanza_profile import (
    LunaStanzaAssetInventory,
    LunaStanzaSpanishAssetInventory,
    VerifiedLunaStanzaProfile,
)
from memorii.integrations.hermes_factory import (
    CurrentReleaseBootstrapV3HostMaterialBuilder,
    _build_local_level2_runtime_binding,
    _LocalLevel2IngressResolver,
    build_local_level2_runtime_binding,
)
from memorii.integrations.hermes_local_authority import (
    LocalLevel2AuthorityError,
    authorize_local_level2,
    authorize_local_luna_stanza,
    load_local_level2_authority,
    load_local_luna_stanza_profile,
    local_luna_stanza_profile_is_current,
    main,
)

_LUNA_RELEASE = "1" * 64


@pytest.fixture
def fixture_inventory(monkeypatch: pytest.MonkeyPatch) -> LunaStanzaAssetInventory:
    paths = tuple(sorted([
        "resources.json",
        *(f"en/{role}/sample.pt" for role in ("tokenize", "mwt", "pos", "lemma", "depparse", "ner", "pretrain")),
    ]))
    monkeypatch.setattr(
        luna_stanza_profile, "_STANZA_ASSET_FILES",
        tuple((path, sha256(path.encode("ascii")).hexdigest()) for path in paths),
    )
    return LunaStanzaAssetInventory.pinned()


def _stage_english_assets(home: Path, inventory: LunaStanzaAssetInventory) -> None:
    root = home / "memorii" / "luna-stanza-assets"
    for item in inventory.files:
        target = root / item.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(item.path.encode("ascii"))


def _authorize(home: Path, *, now: datetime, inventory: LunaStanzaAssetInventory) -> VerifiedLunaStanzaProfile:
    authorize_local_level2(hermes_home=home, now=now)
    _stage_english_assets(home, inventory)
    return authorize_local_luna_stanza(
        hermes_home=home,
        model_release_sha256=_LUNA_RELEASE,
        now=now,
    )


def test_stanza_inventory_rejects_a_model_outside_the_pinned_asset_set() -> None:
    inventory = LunaStanzaAssetInventory.pinned().model_dump(mode="json")
    inventory["files"][3]["sha256"] = "a" * 64
    with pytest.raises(ValidationError, match="requires the pinned asset inventory"):
        LunaStanzaAssetInventory.model_validate(inventory)


def test_optional_spanish_assets_are_bound_and_verified(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fixture_inventory: LunaStanzaAssetInventory,
) -> None:
    paths = tuple(sorted([
        "resources.json", "es/pretrain/second.pt",
        *(f"es/{role}/sample.pt" for role in (
            "backward_charlm", "depparse", "forward_charlm", "lemma", "mwt", "ner", "pos", "pretrain", "tokenize",
        )),
    ]))
    monkeypatch.setattr(
        luna_stanza_profile, "_SPANISH_STANZA_ASSET_FILES",
        tuple((path, sha256(path.encode("ascii")).hexdigest()) for path in paths),
    )
    spanish = LunaStanzaSpanishAssetInventory.pinned()
    now = datetime.now(UTC)
    english = _authorize(tmp_path, now=now, inventory=fixture_inventory)
    assert english.spanish_stanza_manifest is None
    english_payload = json.loads((tmp_path / "memorii" / "local-luna-stanza.json").read_bytes())
    assert "spanish_stanza_assets" not in english_payload
    for item in spanish.files:
        target = english.asset_root / item.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(item.path.encode("ascii"))
    bilingual = authorize_local_luna_stanza(
        hermes_home=tmp_path, model_release_sha256=_LUNA_RELEASE, now=now,
        spanish_stanza_assets=spanish,
    )
    assert bilingual.spanish_stanza_manifest is not None
    assert bilingual.stanza_manifest_digest != english.stanza_manifest_digest
    assert load_local_luna_stanza_profile(hermes_home=tmp_path, now=now) == bilingual
    (bilingual.asset_root / "es" / "ner" / "sample.pt").write_bytes(b"changed")
    with pytest.raises(LocalLevel2AuthorityError, match="local Luna/Stanza profile authorization is unavailable"):
        load_local_luna_stanza_profile(hermes_home=tmp_path, now=now)


def test_local_recovery_opt_in_binds_verified_profile_and_private_owner_bytes(
    tmp_path: Path, fixture_inventory: LunaStanzaAssetInventory,
) -> None:
    assert load_local_luna_stanza_profile(hermes_home=tmp_path) is None
    now = datetime.now(UTC)
    current = _authorize(tmp_path, now=now, inventory=fixture_inventory)
    loaded = load_local_luna_stanza_profile(hermes_home=tmp_path, now=now)
    assert loaded == current
    assert current.model == "gpt-6-luna"
    assert current.model_release_sha256 == _LUNA_RELEASE
    assert current.stanza_manifest.contract().manifest_digest == current.stanza_manifest_digest
    assert current.checker_fingerprint == luna_stanza_profile.luna_stanza_checker_fingerprint()
    sidecar = load_local_level2_authority(hermes_home=tmp_path, now=now)
    assert current.bootstrap_sidecar_digest == sidecar["sidecar_digest"]
    assert current.installation_id == sidecar["installation_id"]
    path = tmp_path / "memorii" / "local-luna-stanza.json"
    assert path.stat().st_mode & 0o077 == 0
    assert local_luna_stanza_profile_is_current(hermes_home=tmp_path, profile=current)
    path.unlink()
    assert not local_luna_stanza_profile_is_current(hermes_home=tmp_path, profile=current)


def test_configured_model_is_bound_to_profile_and_egress(
    tmp_path: Path, fixture_inventory: LunaStanzaAssetInventory,
) -> None:
    now = datetime.now(UTC)
    original = _authorize(tmp_path, now=now, inventory=fixture_inventory)
    selected = authorize_local_luna_stanza(
        hermes_home=tmp_path, model="gpt-5.4-nano", model_release_sha256=_LUNA_RELEASE, now=now,
    )
    assert selected.model == "gpt-5.4-nano"
    assert selected.profile_digest != original.profile_digest
    assert not local_luna_stanza_profile_is_current(hermes_home=tmp_path, profile=original)
    assert load_local_luna_stanza_profile(hermes_home=tmp_path, now=now) == selected
    resolver = _LocalLevel2IngressResolver(
        installation_id=selected.installation_id, operator_id="local-user", agent_id="local-agent",
        authority_is_current=lambda: True, luna_stanza_profile=selected,
    )
    envelope = resolver.issue(SimpleNamespace(
        session_id="session-0", user_id="local-user", agent_id="local-agent", received_at=now,
    ))
    egress = resolver.resolve(envelope, now).semantic_egress_governance
    assert egress is not None
    assert egress.model == selected.model
    assert egress.classification == selected.egress_classification

    path = tmp_path / "memorii" / "local-luna-stanza.json"
    payload = json.loads(path.read_bytes())
    payload["model"] = "gpt-6-luna"
    path.write_text(json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n", encoding="ascii")
    with pytest.raises(LocalLevel2AuthorityError, match="local Luna/Stanza profile authorization is unavailable"):
        load_local_luna_stanza_profile(hermes_home=tmp_path, now=now)


@pytest.mark.parametrize("model", ["", "--flag", "gpt-6-luna override", "a" * 81])
def test_configured_model_rejects_invalid_provider_identifiers(
    tmp_path: Path, fixture_inventory: LunaStanzaAssetInventory, model: str,
) -> None:
    now = datetime.now(UTC)
    _authorize(tmp_path, now=now, inventory=fixture_inventory)
    with pytest.raises(LocalLevel2AuthorityError, match="local Luna/Stanza profile authorization is unavailable"):
        authorize_local_luna_stanza(hermes_home=tmp_path, model=model, model_release_sha256=_LUNA_RELEASE, now=now)


@pytest.mark.parametrize("mutation", [
    "nonprivate", "nonprivate_base", "symlink", "unrecognized_field", "renewed", "checker", "model_bytes", "asset_root",
])
def test_present_unverifiable_opt_in_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str, fixture_inventory: LunaStanzaAssetInventory,
) -> None:
    now = datetime.now(UTC)
    current = _authorize(tmp_path, now=now, inventory=fixture_inventory)
    path = tmp_path / "memorii" / "local-luna-stanza.json"
    if mutation == "nonprivate":
        path.chmod(0o644)
    elif mutation == "nonprivate_base":
        (tmp_path / "memorii" / "local-level2.json").chmod(0o644)
        assert not local_luna_stanza_profile_is_current(hermes_home=tmp_path, profile=current)
    elif mutation == "symlink":
        copy = path.with_name("other.json")
        path.rename(copy)
        path.symlink_to(copy)
    elif mutation == "unrecognized_field":
        payload = json.loads(path.read_bytes())
        payload["extra"] = True
        path.write_text(json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n", encoding="ascii")
    elif mutation == "renewed":
        now += timedelta(seconds=1)
        authorize_local_level2(hermes_home=tmp_path, now=now)
    elif mutation == "checker":
        monkeypatch.setattr(luna_stanza_profile, "luna_stanza_checker_fingerprint", lambda: "e" * 64)
    elif mutation == "model_bytes":
        (current.asset_root / "en" / "ner" / "sample.pt").write_bytes(b"staged bytes changed")
    else:
        replacement = current.asset_root.with_name("replacement")
        current.asset_root.rename(replacement)
        current.asset_root.symlink_to(replacement, target_is_directory=True)
    with pytest.raises(LocalLevel2AuthorityError, match="local Luna/Stanza profile authorization is unavailable"):
        load_local_luna_stanza_profile(hermes_home=tmp_path, now=now)


def test_cli_requires_explicit_acknowledgement_and_emits_profile_identity(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], fixture_inventory: LunaStanzaAssetInventory,
) -> None:
    authorize_local_level2(hermes_home=tmp_path)
    _stage_english_assets(tmp_path, fixture_inventory)
    inventory_path = tmp_path / "verified-english-assets.json"
    inventory_path.write_text(
        json.dumps(fixture_inventory.model_dump(mode="json"), sort_keys=True, separators=(",", ":")) + "\n",
        encoding="ascii",
    )
    inventory_path.chmod(0o600)
    command = [
        "authorize-local-luna-stanza",
        "--hermes-home", str(tmp_path),
        "--model", "gpt-5.4-nano",
        "--model-release-sha256", _LUNA_RELEASE,
        "--stanza-inventory", str(inventory_path),
    ]
    with pytest.raises(SystemExit, match="2"):
        main(command)
    assert load_local_luna_stanza_profile(hermes_home=tmp_path) is None
    capsys.readouterr()
    assert main([*command, "--acknowledge-luna-egress-and-stanza-memory"]) == 0
    profile = load_local_luna_stanza_profile(hermes_home=tmp_path)
    assert profile is not None
    assert profile.model == "gpt-5.4-nano"
    assert json.loads(capsys.readouterr().out) == {"available": True, "profile_digest": profile.profile_digest}


def test_authenticated_ingress_binds_egress_model_and_exact_selected_profile(
    tmp_path: Path, fixture_inventory: LunaStanzaAssetInventory,
) -> None:
    now = datetime.now(UTC)
    profile = _authorize(tmp_path, now=now, inventory=fixture_inventory)
    updated = authorize_local_luna_stanza(
        hermes_home=tmp_path, model_release_sha256="2" * 64, now=now,
    )

    def egress_for(selection: VerifiedLunaStanzaProfile | None) -> AuthenticatedSemanticEgressGovernance:
        resolver = _LocalLevel2IngressResolver(
            installation_id=profile.installation_id, operator_id="local-user", agent_id="local-agent",
            authority_is_current=lambda: True, luna_stanza_profile=selection,
        )
        envelope = resolver.issue(SimpleNamespace(
            session_id="session-0", user_id="local-user", agent_id="local-agent", received_at=now,
        ))
        egress = resolver.resolve(envelope, now).semantic_egress_governance
        assert egress is not None
        return egress

    default = egress_for(None)
    current = egress_for(profile)
    assert default.model == "gpt-4.1-nano"
    assert default.classification == "local_level2_project_assertions"
    assert current.model == "gpt-6-luna"
    assert current.classification == profile.egress_classification
    assert current.classification != egress_for(updated).classification


@pytest.mark.parametrize(("selected", "ordinary"), [(False, True), (True, True), (True, False)])
def test_ordinary_installed_factory_forwards_only_a_current_verified_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, selected: bool, ordinary: bool,
    fixture_inventory: LunaStanzaAssetInventory,
) -> None:
    now = datetime.now(UTC)
    if selected:
        profile = _authorize(tmp_path, now=now, inventory=fixture_inventory)
    else:
        profile = None
        authorize_local_level2(hermes_home=tmp_path, now=now)

    class _CompositionReached(RuntimeError):
        pass

    def observe(**kwargs):
        assert kwargs.get("luna_stanza_profile") == (profile if ordinary else None)
        assert kwargs["authorization_is_current"]()
        if selected and ordinary:
            (tmp_path / "memorii" / "local-luna-stanza.json").unlink()
            assert not kwargs["authorization_is_current"]()
        raise _CompositionReached

    monkeypatch.setattr(CurrentReleaseBootstrapV3HostMaterialBuilder, "build_capability", observe)
    context = SimpleNamespace(
        hermes_home=tmp_path,
        storage_root=tmp_path / "memorii",
        user_id="raw:user:owner",
        agent_identity="profile:primary",
        agent_context="primary",
        agent_workspace="hermes",
        parent_session_id=None,
        platform="cli",
    )
    with pytest.raises(_CompositionReached):
        if ordinary:
            build_local_level2_runtime_binding(context)
        else:
            _build_local_level2_runtime_binding(context, _select_luna_stanza_recovery=False)

"""Controlled installed ISO-date write/read proof; requires selected offline assets."""
from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import entry_points
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from memorii.core.provider.open_graph_read import OpenGraphLiteral, OpenGraphReadRequest
from memorii.core.semantic_ingestion.luna_project_assertion_transport import LunaResponsesSdkError
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.core.semantic_ingestion.source_literal_date_role import SourceDateRoleLanePolicyV1, SourceDateRolePackV1
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_open_graph_profile_v2,
    select_local_source_literal_date_capability,
)


def _copy(source: Path, root: Path, relative: str) -> OpenGraphAsset:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return OpenGraphAsset(relative_path=relative, sha256=sha256(target.read_bytes()).hexdigest())


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_installed_iso_date_commits_and_is_scoped_readable_after_reopen(tmp_path, monkeypatch, mode):
    names = ("MEMORII_TEST_STANZA_ASSETS", "MEMORII_TEST_SPACY_MODEL", "MEMORII_TEST_OPEN_DETECTOR")
    if any(not os.environ.get(name) for name in names):
        pytest.skip("explicit offline Stanza, spaCy and language detector assets are required")
    stanza_root = Path(os.environ["MEMORII_TEST_STANZA_ASSETS"])
    spacy_root = Path(os.environ["MEMORII_TEST_SPACY_MODEL"])
    root = tmp_path / "memorii" / "open-graph-assets"
    authorize_local_level2(hermes_home=tmp_path)
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_files = tuple(_copy(stanza_root / name, root, name) for name, _ in inventory.files)
    spacy_files = tuple(_copy(path, root, "spacy/en/" + path.relative_to(spacy_root).as_posix())
                        for path in sorted(spacy_root.rglob("*")) if path.is_file())
    detector = _copy(Path(os.environ["MEMORII_TEST_OPEN_DETECTOR"]), root, "language/lid.ftz")
    stanza = OpenGraphStanzaPack(language="en", analyzer_id=inventory.analyzer_id,
        library_version=inventory.library_version, adapter_version=inventory.adapter_version,
        distribution_wheel_sha256=inventory.distribution_wheel_sha256, processors=inventory.processor_configuration,
        assets=stanza_files)
    spacy = OpenGraphSpacyPack(language="en", analyzer_id="independent-spacy-en", library_version="3.8.14",
        adapter_version="test", distribution_wheel_sha256="d" * 64, processors=("parser",),
        assets=spacy_files, model_path="spacy/en")
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("dobj", "obj"),
        argument_dependencies=("compound", "det"), terminal_punctuation=(".",))
    select_local_open_graph_profile_v2(hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0, minimum_margin_ppm=0,
        language_pairs=(OpenGraphLanguagePair(language="en", stanza=stanza, spacy=spacy,
            stanza_structure=structure, spacy_structure=structure),))
    shared = dict(subject_dependencies=("nsubj",), forbidden_lemmas=("if", "never", "no", "not"),
        forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
        terminal_punctuation=(".",))
    role_pack = SourceDateRolePackV1.create(language="en", stanza=SourceDateRoleLanePolicyV1(
        date_dependencies=("obl:unmarked",), subtree_dependencies=("case", "nmod"),
        allowed_dependencies=("case", "nmod", "nsubj", "obl:unmarked", "punct", "root"), **shared),
        spacy=SourceDateRoleLanePolicyV1(date_dependencies=("npadvmod",), subtree_dependencies=("prep", "punct"),
        allowed_dependencies=("npadvmod", "nsubj", "prep", "punct", "root"), **shared))
    select_local_source_literal_date_capability(hermes_home=tmp_path, language_packs=(role_pack,))
    text = "Lina scheduled 2027-12-04."
    quote = text[:-1]
    response = {"abstained": False, "mentions": [{"id": "person", "quote": "Lina", "context_quote": quote,
        "type_label": None}], "literals": [{"id": "day", "type_label": "date", "canonical_value": "2027-12-04",
        "quote": "2027-12-04", "context_quote": quote}], "relationships": [{"id": "fact", "label": "scheduled",
        "subject_id": "person", "object_id": "day", "assertion_quote": quote, "anchor_quote": "scheduled",
        "polarity": "positive", "commitment": "asserted", "attributed_to_id": None, "temporal_quotes": []}],
        "action_states": [], "corrections": [], "retractions": []}
    calls = []
    sdk = ModuleType("openai")
    def create(**kwargs):
        calls.append(kwargs)
        if mode == "fallback":
            raise LunaResponsesSdkError("controlled failure", status_code=503)
        return SimpleNamespace(status="completed", model="controlled-model", output=[], output_text=json.dumps(response))
    def client(**kwargs):
        assert kwargs["max_retries"] == 0
        return SimpleNamespace(responses=SimpleNamespace(create=create))
    sdk.OpenAI, sdk.OpenAIError = client, LunaResponsesSdkError
    monkeypatch.setitem(sys.modules, "openai", sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path,
        session_id="session:date", user_id="user:date", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    options = {"enable_ontology_observer": False, "enable_experimental_source_literal_dates": True}
    binding = factory.load()(context, **options)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(user_content=text, assistant_content="Understood.", messages=[
            {"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC))
        runtime.wait_for_idle(timeout=600)
        assert len(calls) == (1 if mode == "primary" else 3)
        assert all("exact ISO calendar date" in call["input"][0]["content"][0]["text"] for call in calls)
        records = binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
        assert len([record for record in records if record.record_kind == "claim_assertion"]) == 1
    finally:
        runtime.close(timeout=10)
    reopened = factory.load()(context, **options)
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=600)
        result = reopened.completed_turn_runtime.read_open_graph(request=OpenGraphReadRequest(predicate="scheduled"),
            session_id=context.session_id, authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and len(result.claims) == 1
        claim, = result.claims
        assert claim.subject.mention == "Lina" and isinstance(claim.object, OpenGraphLiteral)
        assert (claim.object.literal_type, claim.object.canonical_value, claim.object.quote) == ("date", "2027-12-04", "2027-12-04")
        assert text[claim.object.start:claim.object.end] == claim.object.quote
        assert (claim.quote, claim.quote_start, claim.quote_end) == (quote, 0, len(quote))
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

"""Opt-in future installed graph proof; requires the actual selected local assets.

This is an acceptance test, not a claim that nominal atomic publication is
implemented. With assets explicitly supplied it must commit and reopen a
source-grounded generic relationship for both primary and fallback paths.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.provider.open_graph_read import OpenGraphReadRequest
from memorii.core.semantic_ingestion.contracts import (
    ProviderEntityObject,
    ProviderFact,
    ProviderMention,
    ProviderSemanticProposal,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaOpenGraphTransport,
    ProjectAssertionDispatchResult,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.nominal_role_profile import (
    NominalCapabilityConfigV1,
    NominalDependencyStepV1,
    NominalLanguagePackV1,
    RelationalNounPackV1,
    RelationalNounPatternV1,
    RelationalNounScopeV1,
)
from memorii.core.semantic_ingestion.nominal_role_replay import directory_fingerprint
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_nominal_capability,
    select_local_open_graph_profile_v2,
)


def _copy(source: Path, root: Path, relative: str) -> OpenGraphAsset:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    digest = sha256()
    with target.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return OpenGraphAsset(relative_path=relative, sha256=digest.hexdigest())


def _pack() -> NominalLanguagePackV1:
    def step(direction, relation):
        return NominalDependencyStepV1(direction=direction, relations=(relation,))
    up = step("up", "nsubj")
    stanza = RelationalNounPatternV1(
        predicate_upos=("NOUN",), subject_path=(step("down", "nmod"),), object_path=(up,),
        assertion_path=(up, step("down", "cop")), assertion_upos=("AUX",), name_component_upos=("PROPN",),
    )
    spacy = RelationalNounPatternV1(
        predicate_upos=("NOUN",), subject_path=(step("down", "prep"), step("down", "pobj")),
        object_path=(up, step("down", "attr")), assertion_path=(up,), assertion_upos=("AUX",),
        name_component_upos=("PROPN",),
    )
    common = dict(forbidden_lemmas=("never", "no", "not"),
                  forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
                  terminal_punctuation=(".",))
    stanza_scope = RelationalNounScopeV1(
        allowed_dependencies=("case", "compound", "cop", "det", "flat", "nmod", "nsubj", "punct", "root"), **common,
    )
    spacy_scope = RelationalNounScopeV1(
        allowed_dependencies=("attr", "compound", "det", "nsubj", "pobj", "prep", "punct", "root"), **common,
    )
    return NominalLanguagePackV1(language="en", index_kind="wordnet_direct", relational_noun=RelationalNounPackV1(
        stanza_patterns=(stanza,), spacy_patterns=(spacy,), stanza_scope=stanza_scope, spacy_scope=spacy_scope,
    ))


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_installed_nominal_source_fact_commits_and_reopens(tmp_path, monkeypatch, mode):
    required = (
        "MEMORII_TEST_STANZA_ASSETS", "MEMORII_TEST_SPACY_MODEL", "MEMORII_TEST_OPEN_DETECTOR",
        "MEMORII_TEST_NOMINAL_WORDNET", "MEMORII_TEST_NOMINAL_OMW", "MEMORII_TEST_NOMINAL_NOMLEX",
        "MEMORII_TEST_NOMINAL_ROLE_MODEL",
    )
    if any(not os.environ.get(name) for name in required):
        pytest.skip("explicit offline analyzer, lexical and semantic-role model assets are required")
    stanza_root = Path(os.environ["MEMORII_TEST_STANZA_ASSETS"])
    spacy_root = Path(os.environ["MEMORII_TEST_SPACY_MODEL"])
    root = tmp_path / "memorii" / "open-graph-assets"
    authorize_local_level2(hermes_home=tmp_path)
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_files = tuple(_copy(stanza_root / name, root, name) for name, _ in inventory.files)
    spacy_files = tuple(_copy(path, root, "spacy/en/" + path.relative_to(spacy_root).as_posix())
                        for path in sorted(spacy_root.rglob("*")) if path.is_file())
    detector = _copy(Path(os.environ["MEMORII_TEST_OPEN_DETECTOR"]), root, "language/lid.176.ftz")
    stanza = OpenGraphStanzaPack(language="en", analyzer_id=inventory.analyzer_id,
        library_version=inventory.library_version, adapter_version=inventory.adapter_version,
        distribution_wheel_sha256=inventory.distribution_wheel_sha256, processors=inventory.processor_configuration,
        assets=stanza_files)
    spacy = OpenGraphSpacyPack(language="en", analyzer_id="independent-spacy-en", library_version="3.8.14",
        adapter_version="test", distribution_wheel_sha256="d" * 64, processors=("parser",),
        assets=spacy_files, model_path="spacy/en")
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("dobj", "obj"),
                                         argument_dependencies=("compound", "det"), terminal_punctuation=(".",))
    select_local_open_graph_profile_v2(
        hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0,
        minimum_margin_ppm=0, language_pairs=(OpenGraphLanguagePair(
            language="en", stanza=stanza, spacy=spacy, stanza_structure=structure, spacy_structure=structure),),
    )
    wordnet = _copy(Path(os.environ["MEMORII_TEST_NOMINAL_WORDNET"]), root, "nominal/wordnet.zip")
    omw = _copy(Path(os.environ["MEMORII_TEST_NOMINAL_OMW"]), root, "nominal/omw.zip")
    nomlex = _copy(Path(os.environ["MEMORII_TEST_NOMINAL_NOMLEX"]), root, "nominal/nomlex")
    model_source = Path(os.environ["MEMORII_TEST_NOMINAL_ROLE_MODEL"])
    model_root = root / "nominal" / "role-model"
    shutil.copytree(model_source, model_root)
    config = NominalCapabilityConfigV1(wordnet=wordnet, multilingual=omw, nomlex=nomlex,
        role_model_relative_path="nominal/role-model", role_model_fingerprint=directory_fingerprint(model_root),
        language_packs=(_pack(),))
    select_local_nominal_capability(hermes_home=tmp_path, config=config)
    text = "The curator of Meridian is Lina."
    quote = text[:-1]
    calls = []
    def dispatch(_self, _request, *, permit):
        assert permit()
        calls.append(mode)
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        proposal = ProviderSemanticProposal(mentions=(
            ProviderMention(local_id="a", mention_quote="Meridian", mention_context_quote=quote),
            ProviderMention(local_id="b", mention_quote="Lina", mention_context_quote=quote),
        ), facts=(ProviderFact(local_id="fact", predicate_id="curator", subject_entity_ref="a",
            object=ProviderEntityObject(entity_ref="b"), assertion_quote=quote, predicate_anchor_quote="curator",
            polarity="positive", commitment="asserted"),), abstained=False)
        response = json.dumps({"abstained": False, "mentions": [
            {"id": "a", "quote": "Meridian", "context_quote": quote, "type_label": None},
            {"id": "b", "quote": "Lina", "context_quote": quote, "type_label": None}],
            "relationships": [{"id": "fact", "label": "curator", "subject_id": "a", "object_id": "b",
                "assertion_quote": quote, "anchor_quote": "curator", "polarity": "positive",
                "commitment": "asserted", "attributed_to_id": None, "temporal_quotes": []}],
            "literals": [], "action_states": [], "corrections": [], "retractions": []}).encode()
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=response)
    monkeypatch.setattr(LunaOpenGraphTransport, "dispatch_once", dispatch)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path,
        session_id="session:nominal", user_id="user:nominal", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False, enable_experimental_nominal=True)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(user_content=text, assistant_content="Understood.", messages=[
            {"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC))
        runtime.wait_for_idle(timeout=600)
        assert len(calls) == (1 if mode == "primary" else 3)
        records = binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
        assert len([item for item in records if item.record_kind == "claim_assertion"]) == 1
    finally:
        runtime.close(timeout=10)
    reopened = factory.load()(context, enable_ontology_observer=False, enable_experimental_nominal=True)
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=600)
        result = reopened.completed_turn_runtime.read_open_graph(request=OpenGraphReadRequest(predicate="curator"),
            session_id=context.session_id, authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and len(result.claims) == 1
        claim, = result.claims
        assert (claim.subject.mention, claim.object.mention) == ("Meridian", "Lina")
        assert (claim.quote, claim.quote_start, claim.quote_end) == (quote, 0, len(quote))
        assert claim.quote == text[claim.quote_start:claim.quote_end]
        plane = reopened.service._memory_plane
        verifier = reopened.service._semantic_atomic_store
        rows = plane.read_exact_catalog_snapshot(lambda _revision, records: records)
        nominal, = (row for row in rows if row.source_kind == "semantic_ingestion_nominal_normalization_publication")
        projection, = (row for row in rows if row.memory_id == claim.projection_id)
        required: set[str] = set()
        assert verifier._verify_bootstrap_v3_runtime_projection(
            projection, records=rows, require_legacy=False, required_ids=set(), nominal_required_ids=required,
        ) == "verified"
        assert nominal.memory_id in required
        assert verifier._verify_bootstrap_v3_runtime_projection(
            projection, records=tuple(row for row in rows if row.memory_id != nominal.memory_id),
            require_legacy=False, required_ids=set(), nominal_required_ids=set(),
        ) == "unavailable"

        suppressed_view = SimpleNamespace(
            filter_records=lambda records: tuple(row for row in records if row.memory_id != nominal.memory_id),
            is_revoked_source=lambda _source: False, is_revoked_record=lambda _record: False,
        )
        monkeypatch.setattr(reopened.service, "_catalog_read_suppression_view", lambda _records: suppressed_view)
        suppressed = reopened.completed_turn_runtime.read_open_graph(
            request=OpenGraphReadRequest(predicate="curator"), session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC),
        )
        assert suppressed.status == "unavailable" and not suppressed.claims
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

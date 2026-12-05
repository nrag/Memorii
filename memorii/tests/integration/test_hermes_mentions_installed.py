"""Opt-in installed source-mention publication, protected read and reopen."""

from __future__ import annotations

import os
import sysconfig
from contextlib import contextmanager
from datetime import UTC, datetime
from importlib import import_module
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.memory_plane.models import CanonicalMemoryRecord, CommitStatus, MemoryDomain
from memorii.core.semantic_ingestion.contracts import ProviderMention, ProviderSemanticProposal
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaOpenGraphTransport,
    ProjectAssertionDispatchResult,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.core.semantic_ingestion.source_mention_publication import decode_mention_publication_record
from memorii.core.semantic_ingestion.source_mention_read import SourceMentionReadRequest
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_open_graph_profile_v2,
    select_local_source_mention_capability,
)
from tests.integration.test_hermes_nominal_capability_installed import _copy


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_installed_mention_only_commits_reads_and_reopens(tmp_path, monkeypatch, mode):
    required = ("MEMORII_TEST_STANZA_ASSETS", "MEMORII_TEST_SPACY_MODEL", "MEMORII_TEST_OPEN_DETECTOR")
    if any(not os.environ.get(name) for name in required):
        pytest.skip("explicit offline analyzer and language detector assets are required")
    if os.environ.get("MEMORII_REQUIRE_INSTALLED") == "1":
        roots = {Path(sysconfig.get_path(name)).resolve() for name in ("purelib", "platlib")}
        for name in ("memorii", "memorii.integrations.hermes_factory", "memorii.core.memory_evolution.atomic_store",
                     "memorii.core.provider.service", "memorii.core.semantic_ingestion.source_mention_publication",
                     "memorii.core.semantic_ingestion.source_mention_rederivation"):
            origin = Path(import_module(name).__file__).resolve()
            assert any(root in origin.parents for root in roots), f"{name} was not imported from site-packages: {origin}"
        print("mention fixture: production imports verified in site-packages", flush=True)
    stanza_root, spacy_root = Path(os.environ["MEMORII_TEST_STANZA_ASSETS"]), Path(os.environ["MEMORII_TEST_SPACY_MODEL"])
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
        adapter_version="test", distribution_wheel_sha256="d" * 64, processors=("ner", "parser"),
        assets=spacy_files, model_path="spacy/en")
    structure = OpenGraphStructurePolicy(subject_dependencies=("nsubj",), object_dependencies=("dobj", "obj"),
                                         argument_dependencies=("compound", "det"), terminal_punctuation=(".",))
    select_local_open_graph_profile_v2(hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0, minimum_margin_ppm=0,
        language_pairs=(OpenGraphLanguagePair(language="en", stanza=stanza, spacy=spacy,
                                             stanza_structure=structure, spacy_structure=structure),))
    select_local_source_mention_capability(hermes_home=tmp_path)
    calls = []

    def dispatch(_self, _request, *, permit):
        assert permit()
        calls.append(mode)
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        proposal = ProviderSemanticProposal(mentions=(ProviderMention(local_id="person", mention_quote="Lina",
            mention_context_quote="Lina arrived.", proposed_type="person"),), abstained=False)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=b"controlled")

    monkeypatch.setattr(LunaOpenGraphTransport, "dispatch_once", dispatch)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:mention",
        user_id="user:mention", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False, enable_experimental_source_mentions=True)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(user_content="Lina arrived.", assistant_content="Understood.", messages=[
            {"role": "user", "content": "Lina arrived.", "timestamp": "2026-09-24T20:00:00Z"},
            {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id, received_at=datetime.now(UTC))
        runtime.wait_for_idle(timeout=600)
        assert len(calls) == (1 if mode == "primary" else 3)
        records = binding.service._semantic_atomic_store._memory_plane.list_records(
            source_kind="semantic_ingestion_mention_publication")
        assert len(records) == 1
        publication = decode_mention_publication_record(records[0])
        request = SourceMentionReadRequest(recovery_key_digest=publication.recovery_key_digest)
        result = runtime.read_source_mentions(request=request, session_id=context.session_id,
            authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and len(result.mentions) == 1
        assert (result.mentions[0].quote, result.mentions[0].start, result.mentions[0].end) == ("Lina", 0, 4)
        assert result.mentions[0].type_status == "unverified"
        if mode == "primary":
            store, plane = binding.service._semantic_atomic_store, binding.service._memory_plane
            linearized = plane.read_snapshot_linearized
            snapshots = []
            inserted = CanonicalMemoryRecord(memory_id="test:late-partial-source", domain=MemoryDomain.EXECUTION,
                text="", status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_prepared_source",
                timestamp=datetime.now(UTC), content={"prepared_source_codec": "model_partial_prepared_source.v4"})

            @contextmanager
            def preflight():
                yield {}

            def race(callback):
                def inside(revision, records):
                    snapshots.append(revision)
                    return callback(revision, records + ((inserted,) if len(snapshots) == 2 else ()))
                return linearized(inside)

            with monkeypatch.context() as patch:
                patch.setattr(store, "partial_snapshot_preflight", preflight)
                patch.setattr(plane, "read_snapshot_linearized", race)
                withheld = runtime.read_source_mentions(request=request, session_id=context.session_id,
                    authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
            assert len(snapshots) == 2 and withheld.status == "unavailable" and not withheld.mentions
        denied = runtime.read_source_mentions(request=request, session_id=context.session_id,
            authenticated_author_id="foreign-author", now=datetime.now(UTC))
        assert denied.status == "unavailable" and not denied.mentions
    finally:
        runtime.close(timeout=10)
    reopened = factory.load()(context, enable_ontology_observer=False, enable_experimental_source_mentions=True)
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=600)
        result = reopened.completed_turn_runtime.read_source_mentions(request=request, session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and result.mentions[0].quote == "Lina"
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

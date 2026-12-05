"""Opt-in installed source-event publication, protected read and reopen."""

from __future__ import annotations

import json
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
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.core.semantic_ingestion.source_event_capability import EnrolledSourceEventCapability, EventLanguagePack
from memorii.core.semantic_ingestion.source_event_observation import (
    EventLanePolicy,
    EventRolePattern,
    EventStatePattern,
)
from memorii.core.semantic_ingestion.source_event_span_completion import (
    EventCompletionLanePolicy,
    EventPhraseLanePolicy,
    EventSpanCompletionSelectionV1,
    observe_event_phrase,
)
from memorii.core.semantic_ingestion.source_event_state_publication import decode_event_state_publication_record
from memorii.core.semantic_ingestion.source_event_state_read import SourceEventStateReadRequest
from memorii.core.semantic_ingestion.source_event_state_rederivation import InstalledEventStateRederiver
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_event_state_capability,
    select_local_open_graph_profile_v2,
)
from tests.integration.test_hermes_nominal_capability_installed import _copy


@pytest.mark.parametrize("mode", ("primary", "fallback"))
def test_installed_event_state_commits_reads_and_reopens(tmp_path, monkeypatch, mode):
    required = ("MEMORII_TEST_STANZA_ASSETS", "MEMORII_TEST_SPACY_MODEL", "MEMORII_TEST_OPEN_DETECTOR")
    if any(not os.environ.get(name) for name in required):
        pytest.skip("explicit offline Stanza, spaCy and language detector assets are required")
    if os.environ.get("MEMORII_REQUIRE_INSTALLED") == "1":
        roots = {Path(sysconfig.get_path(name)).resolve() for name in ("purelib", "platlib")}
        for name in ("memorii", "memorii.integrations.hermes_factory", "memorii.core.memory_evolution.atomic_store",
                     "memorii.core.provider.service", "memorii.core.semantic_ingestion.source_event_capability",
                     "memorii.core.semantic_ingestion.source_event_state_publication",
                     "memorii.core.semantic_ingestion.source_event_span_completion"):
            module = import_module(name)
            origin = Path(module.__file__).resolve()
            assert any(root in origin.parents for root in roots), f"{name} was not imported from site-packages: {origin}"
        print("event fixture: production imports verified in site-packages", flush=True)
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
    select_local_open_graph_profile_v2(hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64,
        language_model=detector, language_runtime_version="0.9.2", minimum_probability_ppm=0, minimum_margin_ppm=0,
        language_pairs=(OpenGraphLanguagePair(language="en", stanza=stanza, spacy=spacy,
                                             stanza_structure=structure, spacy_structure=structure),))
    marker = EventStatePattern(state="finished", marker_lemmas=("finish",), marker_pos=("VERB",), on_event_head=True)
    def policy(manifest, target):
        return EventLanePolicy(analyzer_manifest_digest=manifest.manifest_digest,
            analyzer_fingerprint=manifest.analyzer_fingerprint, event_pos=("VERB",),
            allowed_dependencies=tuple(sorted(("nsubj", target, "punct", "root"))),
            forbidden_lemmas=("never", "no", "not"),
            forbidden_features=(("Mood", "Cnd"), ("Polarity", "Neg"), ("PronType", "Neg")),
            terminal_punctuation=(".",), roles=(EventRolePattern(role="actor", dependencies=("nsubj",)),
                                                   EventRolePattern(role="target", dependencies=(target,))),
            states=(marker,))
    pack = EventLanguagePack(language="en", stanza=policy(stanza.manifest().contract(), "obj"),
                             spacy=policy(spacy.manifest().contract(), "dobj"))
    select_local_event_state_capability(hermes_home=tmp_path, language_packs=(pack,))
    text, quote = "Lina finished Orion.", "Lina finished Orion"
    calls = []
    captured = []
    original_propose = EnrolledSourceEventCapability.propose
    def capture_source_event(self, *, request, material):
        candidate = original_propose(self, request=request, material=material)
        if candidate is not None and candidate.candidate.observation.state is not None:
            captured.append((material.source, candidate))
        return candidate
    monkeypatch.setattr(EnrolledSourceEventCapability, "propose", capture_source_event)
    def dispatch(_self, _request, *, permit):
        assert permit()
        calls.append(mode)
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        proposal = ProviderSemanticProposal(mentions=(
            ProviderMention(local_id="a", mention_quote="Lina", mention_context_quote=quote),
            ProviderMention(local_id="b", mention_quote="Orion", mention_context_quote=quote),
        ), facts=(ProviderFact(local_id="fact", predicate_id="finished", subject_entity_ref="a",
            object=ProviderEntityObject(entity_ref="b"), assertion_quote=quote, predicate_anchor_quote="finished",
            polarity="positive", commitment="asserted"),), abstained=False)
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal,
                                               response_bytes=json.dumps({"controlled": True}).encode())
    monkeypatch.setattr(LunaOpenGraphTransport, "dispatch_once", dispatch)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path, session_id="session:event",
        user_id="user:event", agent_identity="profile:primary", platform="cli", agent_context="primary",
        agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False, enable_experimental_event_state=True)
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
        assert captured
        prepared, candidate = captured[0]
        completion_policy = EventCompletionLanePolicy(required_head_features=(("Tense", "Past"),),
                                                       forbidden_lemmas=("not",))
        phrase_selection = EventSpanCompletionSelectionV1.create(
            source_event_selection_digest=candidate.selection.selection_digest, semantic_model_fingerprint="a" * 64,
            stanza_phrase=EventPhraseLanePolicy(head_dependencies=("obj",)),
            spacy_phrase=EventPhraseLanePolicy(head_dependencies=("dobj",)),
            stanza_completion=completion_policy, spacy_completion=completion_policy)
        phrase = observe_event_phrase(source=prepared, bundle=candidate.bundle, source_selection=candidate.selection,
                                      source_event=candidate.candidate.observation, selection=phrase_selection)
        assert phrase is not None and phrase.event_head.quote == "finished"
        assert phrase.event_phrase.quote == "finished Orion"
        records = binding.service._semantic_atomic_store._memory_plane.list_records(
            source_kind="semantic_ingestion_event_state_publication")
        assert len(records) == 1
        publication = decode_event_state_publication_record(records[0])
        request = SourceEventStateReadRequest(recovery_key_digest=publication.recovery_key_digest)
        plane = binding.service._semantic_atomic_store._memory_plane
        linearized = plane.read_snapshot_linearized
        original_rederive = InstalledEventStateRederiver.__call__
        snapshot_active = False
        snapshots = []
        withdraw_on_second = False

        def track_snapshot(callback):
            def inside(revision, snapshot):
                nonlocal snapshot_active
                snapshot_active = True
                snapshots.append(revision)
                try:
                    if withdraw_on_second and len(snapshots) == 2:
                        snapshot = tuple(row for row in snapshot if row.memory_id != records[0].memory_id)
                    return callback(revision, snapshot)
                finally:
                    snapshot_active = False
            return linearized(inside)

        def check_rederivation_outside_snapshot(self, **kwargs):
            assert not snapshot_active, "model rederivation held the snapshot lock"
            return original_rederive(self, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(plane, "read_snapshot_linearized", track_snapshot)
            patch.setattr(InstalledEventStateRederiver, "__call__", check_rederivation_outside_snapshot)
            result = runtime.read_source_event_states(request=request, session_id=context.session_id,
                authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
            assert len(snapshots) == 2
            if mode == "primary":
                snapshots.clear()
                withdraw_on_second = True
                withdrawn = runtime.read_source_event_states(request=request, session_id=context.session_id,
                    authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
                assert withdrawn.status == "unavailable" and not withdrawn.states
                assert len(snapshots) == 2
        assert result.status == "ok" and len(result.states) == 1
        assert result.states[0].state == "finished" and result.states[0].assertion.quote == quote
        if mode == "primary":
            store = binding.service._semantic_atomic_store
            inserted = CanonicalMemoryRecord(memory_id="test:late-event-partial", domain=MemoryDomain.EXECUTION,
                text="", status=CommitStatus.COMMITTED, source_kind="semantic_ingestion_prepared_source",
                timestamp=datetime.now(UTC), content={"prepared_source_codec": "model_partial_prepared_source.v4"})

            @contextmanager
            def preflight():
                yield {}

            def race(callback):
                return linearized(lambda revision, rows: callback(revision, (*rows, inserted)))

            with monkeypatch.context() as patch:
                patch.setattr(store, "partial_snapshot_preflight", preflight)
                patch.setattr(plane, "read_snapshot_linearized", race)
                withheld = runtime.read_source_event_states(request=request, session_id=context.session_id,
                    authenticated_author_id=binding.absent_author_id, now=datetime.now(UTC))
            assert withheld.status == "unavailable" and not withheld.states
        denied = runtime.read_source_event_states(request=request, session_id=context.session_id,
            authenticated_author_id="foreign-author", now=datetime.now(UTC))
        assert denied.status == "unavailable" and not denied.states
    finally:
        runtime.close(timeout=10)
    reopened = factory.load()(context, enable_ontology_observer=False, enable_experimental_event_state=True)
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=600)
        result = reopened.completed_turn_runtime.read_source_event_states(request=request, session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC))
        assert result.status == "ok" and result.states[0].state == "finished"
        assert (result.states[0].assertion.start, result.states[0].assertion.end) == (0, len(quote))
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

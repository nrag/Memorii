"""Installed Hermes, selected offline sentence model, and real fallback analyzers."""

from __future__ import annotations

import faulthandler
import json
import os
import shutil
import sys
import traceback
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import entry_points, version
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
    owned_segment_text,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.model_sentence_profile import (
    ModelSentenceSelection,
    SentenceModelAsset,
    SentenceRuntimeDependency,
)
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_model_sentence_selection,
    select_local_open_graph_profile_v2,
)


def _asset(source: Path, root: Path, relative: str) -> OpenGraphAsset:
    destination = root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    digest = sha256()
    with destination.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return OpenGraphAsset(relative_path=relative, sha256=digest.hexdigest())


@pytest.mark.parametrize("mode", ("primary", "fallback", "partial", "all_unresolved"))
def test_installed_hermes_model_sentences_commit_and_reopen(tmp_path, monkeypatch, mode, request):
    stanza_path = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    spacy_path = os.environ.get("MEMORII_TEST_SPACY_MODEL")
    detector_path = os.environ.get("MEMORII_TEST_OPEN_DETECTOR")
    sentence_path = os.environ.get("MEMORII_TEST_SENTENCE_ASSETS")
    if not all((stanza_path, spacy_path, detector_path, sentence_path)):
        pytest.skip("requires offline Stanza, spaCy, fastText and sentence model assets")
    root = tmp_path / "memorii" / "open-graph-assets"
    authorize_local_level2(hermes_home=tmp_path)
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_files = tuple(_asset(Path(stanza_path) / path, root, path) for path, _ in inventory.files)
    spacy_root = Path(spacy_path)
    spacy_files = tuple(_asset(path, root, "spacy/en/" + path.relative_to(spacy_root).as_posix())
                        for path in sorted(spacy_root.rglob("*")) if path.is_file())
    detector = _asset(Path(detector_path), root, "language/lid.176.ftz")
    stanza = OpenGraphStanzaPack(
        language="en", analyzer_id=inventory.analyzer_id, library_version=inventory.library_version,
        adapter_version=inventory.adapter_version, distribution_wheel_sha256=inventory.distribution_wheel_sha256,
        processors=inventory.processor_configuration, assets=stanza_files,
    )
    spacy = OpenGraphSpacyPack(
        language="en", analyzer_id="independent-spacy-en", library_version="3.8.14", adapter_version="test",
        distribution_wheel_sha256="d" * 64, processors=("parser",), assets=spacy_files, model_path="spacy/en",
    )
    structure = OpenGraphStructurePolicy(
        subject_dependencies=("nsubj",), object_dependencies=("dobj", "obj"),
        argument_dependencies=("compound", "det"), terminal_punctuation=(".",),
    )
    base = select_local_open_graph_profile_v2(
        hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64, language_model=detector,
        language_runtime_version="0.9.2", minimum_probability_ppm=0, minimum_margin_ppm=0,
        language_pairs=(OpenGraphLanguagePair(language="en", stanza=stanza, spacy=spacy,
                                               stanza_structure=structure, spacy_structure=structure),),
    )
    sentence_root = Path(sentence_path)
    def sentence_assets(directory):
        result = []
        for path in sorted((sentence_root / directory).rglob("*")):
            if path.is_file():
                copied = _asset(path, root, directory + "/" + path.relative_to(sentence_root / directory).as_posix())
                result.append(SentenceModelAsset(relative_path=copied.relative_path, sha256=copied.sha256))
        return tuple(result)
    dependencies = tuple(SentenceRuntimeDependency(distribution=name, version=version(name)) for name in (
        "huggingface-hub", "numpy", "safetensors", "tokenizers", "torch", "transformers", "wtpsplit",
    ))
    selected = ModelSentenceSelection.issue(
        base_selection_digest=base.selection_digest, model_directory="model", tokenizer_directory="tokenizer",
        model_assets=sentence_assets("model"), tokenizer_assets=sentence_assets("tokenizer"),
        python_version=f"{sys.version_info.major}.{sys.version_info.minor}", runtime_dependencies=dependencies,
        split_threshold_ppm=500_000, uncertainty_floor_ppm=25_000,
        max_parent_characters=4096, max_sentence_characters=2048,
    )
    select_local_model_sentence_selection(hermes_home=tmp_path, selection=selected)
    sentences = (("El propietario del proyecto es Pedro.",) if mode == "all_unresolved" else
                 ("Lina repaired Orion.", "El propietario del proyecto es Pedro.") if mode == "partial"
                 else ("Lina repaired Orion.", "Amir called Vega."))
    triples = () if mode == "all_unresolved" else (("Lina", "repaired", "Orion"),) if mode == "partial" else (
        ("Lina", "repaired", "Orion"), ("Amir", "called", "Vega"),
    )
    source_text = " ".join(sentences)
    attempts = []
    if mode in {"partial", "all_unresolved"}:
        faulthandler.dump_traceback_later(210, file=sys.stderr)
        request.addfinalizer(faulthandler.cancel_dump_traceback_later)
        from memorii.core.memory_evolution import writer_admission
        from memorii.core.memory_evolution.atomic_store import SemanticIngestionAtomicStore
        original_snapshot_validator = SemanticIngestionAtomicStore._validate_activated_observation_snapshot
        original_terminal_grammar = writer_admission._is_bootstrap_graph_v3_terminal_write
        original_ledger_grammar = writer_admission._is_activated_observation_ledger_write

        def traced_snapshot_validator(self, proposed, current, proofs):
            accepted = original_snapshot_validator(self, proposed, current, proofs)
            if not accepted:
                snapshot = {record.memory_id: record for record in (*current, *proposed)}
                try:
                    self._replay_current_observation_ledger(snapshot_records=snapshot, selected_artifact_proofs=proofs)
                except (TypeError, ValueError):
                    traceback.print_exc()
            return accepted

        def traced_terminal_grammar(governed, current):
            accepted = original_terminal_grammar(governed, current)
            if not accepted and any(item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_manifest"
                                    for item in governed):
                print("DIAGNOSTIC terminal grammar rejected", [item.content.get("semantic_ingestion_kind") for item in governed])
            return accepted

        def traced_ledger_grammar(governed, current, **kwargs):
            accepted = original_ledger_grammar(governed, current, **kwargs)
            if not accepted and any(item.content.get("semantic_ingestion_kind") == "bootstrap_graph_v3_terminal_manifest"
                                    for item in governed):
                print("DIAGNOSTIC activated ledger rejected", [item.source_kind for item in governed])
            return accepted

        monkeypatch.setattr(SemanticIngestionAtomicStore, "_validate_activated_observation_snapshot", traced_snapshot_validator)
        monkeypatch.setattr(writer_admission, "_is_bootstrap_graph_v3_terminal_write", traced_terminal_grammar)
        monkeypatch.setattr(writer_admission, "_is_activated_observation_ledger_write", traced_ledger_grammar)

    def dispatch(_self, request, *, permit):
        assert permit()
        segment = owned_segment_text(request).strip()
        attempts.append(segment)
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        subject, predicate, obj = triples[sentences.index(segment)]
        proposal = ProviderSemanticProposal(
            mentions=(ProviderMention(local_id="s", mention_quote=subject, mention_context_quote=segment,
                                      proposed_type="person"),
                      ProviderMention(local_id="o", mention_quote=obj, mention_context_quote=segment,
                                      proposed_type="entity")),
            facts=(ProviderFact(local_id="f", predicate_id=predicate, subject_entity_ref="s",
                                object=ProviderEntityObject(entity_ref="o"), assertion_quote=segment,
                                predicate_anchor_quote=predicate, polarity="positive", commitment="asserted"),),
            abstained=False,
        )
        response = json.dumps({
            "abstained": False,
            "mentions": [{"id": "s", "quote": subject, "context_quote": segment, "type_label": "person"},
                         {"id": "o", "quote": obj, "context_quote": segment, "type_label": "entity"}],
            "relationships": [{"id": "f", "label": predicate, "subject_id": "s", "object_id": "o",
                               "assertion_quote": segment, "anchor_quote": predicate, "polarity": "positive",
                               "commitment": "asserted", "attributed_to_id": None, "temporal_quotes": []}],
            "literals": [], "action_states": [], "corrections": [], "retractions": [],
        }).encode()
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=response)

    monkeypatch.setattr(LunaOpenGraphTransport, "dispatch_once", dispatch)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    context = SimpleNamespace(storage_root=tmp_path / "memorii", hermes_home=tmp_path,
                              session_id="session:model-sentence", user_id="user:model-sentence",
                              agent_identity="profile:primary", platform="cli", agent_context="primary",
                              agent_workspace="hermes", parent_session_id=None)
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    binding = factory.load()(context, enable_ontology_observer=False,
                             enable_experimental_partial_sources=mode in {"partial", "all_unresolved"})
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(
            user_content=source_text, assistant_content="Understood.",
            messages=[{"role": "user", "content": source_text, "timestamp": "2026-09-24T20:00:00Z"},
                      {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC),
        )
        runtime.wait_for_idle(timeout=240)
        expected_sentences = () if mode == "all_unresolved" else sentences[:1] if mode == "partial" else sentences
        assert Counter(attempts) == Counter({sentence: 3 if mode == "fallback" else 1 for sentence in expected_sentences})
    finally:
        runtime.close(timeout=10)
    reopened = factory.load()(context, enable_ontology_observer=False,
                              enable_experimental_partial_sources=mode in {"partial", "all_unresolved"})
    assert reopened.completed_turn_runtime is not None
    try:
        reopened.completed_turn_runtime.wait_for_idle(timeout=240)
        indexes = [item.content for item in reopened.service._memory_plane.list_records()
                   if item.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"]
        diagnostics = []
        for index in indexes:
            replay = reopened.service._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
                recovery_key_digest=index["recovery_key_digest"],
            ) if index.get("state") == "found" else None
            if replay is not None:
                proposals = replay.source_normalization_request.proposal_run.proposal_payload.normalized_proposals
                diagnostics.append((index.get("state"), tuple(
                    (proposal.status, tuple((member.kind, getattr(member, "predicate_id", None))
                                            for member in proposal.operation_members)) for proposal in proposals)))
            else:
                diagnostics.append((index.get("state"), None))
        materialized = reopened.service._semantic_atomic_store.semantic_replay_state().materialized_records
        claims = tuple(item.record.claim_identity.assertion_key_at_recording.slot.predicate_id for item in materialized
                       if item.record_kind == "claim_assertion")
        for sentence, (subject, predicate, obj) in zip(sentences[:len(triples)], triples, strict=True):
            result = reopened.completed_turn_runtime.read_open_graph(
                request=OpenGraphReadRequest(predicate=predicate), session_id=context.session_id,
                authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC),
            )
            assert result.status == "ok" and len(result.claims) == 1, (
                f"predicate={predicate}; attempts={attempts}; normalized={diagnostics}; committed={claims}"
            )
            claim, = result.claims
            assert (claim.subject.mention, claim.predicate, claim.object.mention) == (subject, predicate, obj)
            assert claim.quote == (sentence.rstrip(".") if mode == "fallback" else sentence)
            assert source_text[claim.quote_start:claim.quote_end] == claim.quote
        if mode in {"partial", "all_unresolved"}:
            from memorii.core.memory_evolution.admission import SemanticIngestionOutcomeLookupRequest
            from memorii.core.memory_evolution.ingestion_contracts import DeliveryIdentity

            prepared_records = [item for item in reopened.service._memory_plane.list_records()
                                if item.source_kind == "semantic_ingestion_prepared_source"
                                and item.content.get("prepared_source_codec") == "model_partial_prepared_source.v4"]
            assert len(prepared_records) == 1
            with reopened.service._semantic_atomic_store.partial_snapshot_preflight():
                partial = reopened.service._semantic_atomic_store._load_prepared_source_record(
                    prepared_records[0], prepared_records[0].content["source_id"], prepared_records[0].content["source_digest"],
                )
            assert partial.status == "partial" and len(partial.unresolved) == 1
            assert partial.unresolved[0].reason == "language_unsupported"
            if mode == "partial":
                terminals = [item.content.get("reload", {}).get("canonical_source_result", {})
                             .get("canonical_source_result", {}).get("final_status")
                             for item in reopened.service._memory_plane.list_records()
                             if item.source_kind == "semantic_ingestion_bootstrap_graph_v3_terminal_locator"]
                assert terminals and set(terminals) == {"partially_committed"}
            else:
                terminals = reopened.service._memory_plane.list_records(
                    source_kind="semantic_ingestion_model_all_unresolved_terminal",
                )
                assert len(terminals) == 1
                assert not reopened.service._memory_plane.list_records(source_kind="semantic_ingestion_bootstrap_graph_v3_member")
                results = reopened.service._memory_plane.list_records(
                    source_kind="semantic_ingestion_model_all_unresolved_source_result",
                )
                assert len(results) == 1
                from memorii.core.semantic_ingestion.model_graph_authority import decode_all_unresolved_terminal

                terminal = decode_all_unresolved_terminal(bytes.fromhex(terminals[0].content["canonical_hex"]))
                outcomes = reopened.service.reconcile_memory_evolution()
                assert len([item for item in outcomes if item.operation_id == terminal.operation_fence_binding.operation_id
                            and item.failure_code == "source_preparation_unresolved"]) == 1
                assert attempts == []
                atomic = reopened.service._semantic_atomic_store
                snapshot = reopened.service._memory_plane.read_exact_catalog_snapshot(
                    lambda _revision, records: {row.memory_id: row for row in records},
                )
                with atomic.partial_snapshot_preflight():
                    closure = atomic.admitted_model_unresolved_terminal_evidence_records(terminal=terminal, snapshot=snapshot)
                assert results[0] in closure
                assert any(row.source_kind == "semantic_ingestion_observation_ledger_entry" for row in closure)
                missing = {key: row for key, row in snapshot.items() if key != results[0].memory_id}
                with atomic.partial_snapshot_preflight(), pytest.raises(ValueError):
                    atomic.admitted_model_unresolved_terminal_evidence_records(terminal=terminal, snapshot=missing)
            source_record, = (item for item in reopened.service._memory_plane.list_records()
                              if item.source_kind == "semantic_ingestion_source" and item.text == source_text)
            identity = DeliveryIdentity.model_validate(source_record.content["source_admission"]["delivery_identity"])
            outcome = reopened.completed_turn_runtime.lookup_partial_semantic_ingestion_outcome(
                request=SemanticIngestionOutcomeLookupRequest(delivery_identity=identity),
                session_id=context.session_id, authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC),
            )
            assert outcome.available and outcome.outcome.status == (
                "unresolved" if mode == "all_unresolved" else "partially_committed"
            )
            assert len(outcome.outcome.unresolved) == 1 and outcome.outcome.unresolved[0].reason == "language_unsupported"
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

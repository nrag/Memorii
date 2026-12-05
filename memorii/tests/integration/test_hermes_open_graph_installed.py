"""Controlled installed-Hermes proof with real offline language models."""
from __future__ import annotations

import json
import os
import shutil
import sys
import threading
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import entry_points
from pathlib import Path
from types import SimpleNamespace

import pytest
from memorii.core.provider.open_graph_read import OpenGraphReadRequest
from memorii.core.semantic_ingestion import open_luna_stanza_profile as open_profile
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
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    RECOVERY_DISPATCH_PROGRESS_FIELD,
    LunaRecoveryDispatchBatchV2,
    validate_luna_recovery_publication,
)
from memorii.core.semantic_ingestion.luna_stanza_profile import LunaStanzaAssetInventory
from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
    OpenGraphAsset,
    OpenGraphLanguagePair,
    OpenGraphSpacyPack,
    OpenGraphStanzaPack,
    OpenGraphStructurePolicy,
)
from memorii.integrations.hermes_local_authority import (
    authorize_local_level2,
    select_local_open_graph_profile_v2,
)


def _context(home: Path) -> SimpleNamespace:
    return SimpleNamespace(
        storage_root=home / "memorii", hermes_home=home, session_id="session:open-real",
        user_id="user:open-real", agent_identity="profile:primary", platform="cli",
        agent_context="primary", agent_workspace="hermes", parent_session_id=None,
    )


def _copy_asset(source: Path, root: Path, relative: str) -> OpenGraphAsset:
    destination = root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return OpenGraphAsset(relative_path=relative, sha256=sha256(destination.read_bytes()).hexdigest())


@pytest.mark.parametrize("mode", ("fallback", "primary_literal", "primary_lemma", "primary_lemma_es", "primary_inferred", "primary_unavailable", "multi_mixed", "unsupported_language"))
def test_installed_real_analyzers_open_relation_and_reopened_scoped_read(tmp_path, monkeypatch, mode, request):
    stanza_path = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    spacy_path = os.environ.get("MEMORII_TEST_SPACY_MODEL")
    detector_path = os.environ.get("MEMORII_TEST_OPEN_DETECTOR")
    if not all((stanza_path, spacy_path, detector_path)):
        pytest.skip("requires the offline Stanza, spaCy and fastText model assets")
    traces = []
    def trace(frame, event, arg):
        if not frame.f_code.co_filename.endswith((
            "current_bootstrap_v3_dynamic_authority.py", "source_normalization_execution.py",
            "source_normalization_stage.py", "provider/ingestion.py", "memory_evolution/atomic_store.py",
            "bootstrap_graph_builtin.py", "bootstrap_graph_host.py", "bootstrap_graph_coordinator.py",
        )):
            return None
        if event == "return" and (arg is None or type(arg).__name__ in {
            "BootstrapGraphDependentPreGraphNonCommitV3", "BootstrapGraphControlEpochUnavailableV3",
            "BootstrapGraphPlanUnavailableV3", "BootstrapGraphFinalizedFailureV3", "SourceNormalizationNonCommit",
            "LunaStanzaRecoveryResult",
        }) and frame.f_code.co_filename.endswith((
            "bootstrap_graph_builtin.py", "bootstrap_graph_host.py", "bootstrap_graph_coordinator.py",
            "source_normalization_execution.py", "current_bootstrap_v3_dynamic_authority.py",
        )):
            traces.append((frame.f_code.co_name, frame.f_lineno, "return", f"{type(arg).__name__}: {arg}"[:300]))
            if frame.f_code.co_name == "_active_capability_bindings":
                traces.append(("capability_context", frame.f_lineno, "coordinates", str({
                    name: frame.f_locals.get(name) for name in ("registered", "proposal_fingerprint", "status_coordinate")
                })[:1200]))
        if event == "exception" and not isinstance(arg[1], GeneratorExit | StopIteration) and frame.f_code.co_filename.endswith((
            "current_bootstrap_v3_dynamic_authority.py", "source_normalization_execution.py",
            "source_normalization_stage.py", "provider/ingestion.py", "memory_evolution/atomic_store.py",
            "bootstrap_graph_builtin.py", "bootstrap_graph_host.py", "bootstrap_graph_coordinator.py",
        )):
            traces.append((frame.f_code.co_name, frame.f_lineno, type(arg[1]).__name__, str(arg[1])[:300]))
        return trace
    threading.settrace(trace)
    request.addfinalizer(lambda: threading.settrace(None))
    stanza_root, spacy_root, detector = Path(stanza_path), Path(spacy_path), Path(detector_path)
    authorize_local_level2(hermes_home=tmp_path)
    root = tmp_path / "memorii" / "open-graph-assets"
    inventory = LunaStanzaAssetInventory.pinned().analyzer_manifest()
    stanza_files = tuple(_copy_asset(stanza_root / path, root, path) for path, _digest in inventory.files)
    spacy_files = tuple(_copy_asset(path, root, "spacy/en/" + path.relative_to(spacy_root).as_posix())
                        for path in sorted(spacy_root.rglob("*")) if path.is_file())
    language_model = _copy_asset(detector, root, "language/lid.176.ftz")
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
    pairs = [OpenGraphLanguagePair(
        language="en", stanza=stanza, spacy=spacy, stanza_structure=structure, spacy_structure=structure,
    )]
    if mode == "primary_lemma_es":
        config_path = os.environ.get("MEMORII_TEST_OPEN_CONFIG")
        if config_path is None:
            pytest.skip("requires the independently provisioned Spanish analyzer pack")
        config = json.loads(Path(config_path).read_text())
        spanish, = (OpenGraphLanguagePair.model_validate(pair) for pair in config["language_pairs"]
                    if pair["language"] == "es")
        for asset in (*spanish.stanza.assets, *spanish.spacy.assets):
            assert _copy_asset(stanza_root / asset.relative_path, root, asset.relative_path) == asset
        pairs.append(spanish)
    selection = select_local_open_graph_profile_v2(
        hermes_home=tmp_path, model="controlled-model", model_release_sha256="a" * 64, language_model=language_model,
        language_runtime_version="0.9.2", minimum_probability_ppm=0, minimum_margin_ppm=0,
        language_pairs=tuple(pairs),
    )
    if mode == "primary_lemma":
        original_files = open_profile.files

        class ChangedQualifier:
            def __init__(self, source):
                self.source = source

            def read_bytes(self):
                return self.source.read_bytes() + b"\n# changed qualifier"

        class ChangedCore:
            def __init__(self, source):
                self.source = source

            def joinpath(self, name):
                value = self.source.joinpath(name)
                return ChangedQualifier(value) if name == "semantic_ingestion/source_literal_qualification.py" else value

        def changed_files(package):
            source = original_files(package)
            return ChangedCore(source) if package == "memorii.core" else source

        with monkeypatch.context() as changed:
            changed.setattr(open_profile, "files", changed_files)
            assert open_profile.open_graph_component_fingerprint_v2() != selection.component_fingerprint
            with pytest.raises(ValueError, match="does not bind installed components"):
                selection.verify_inputs(installation_id=selection.installation_id,
                                        bootstrap_sidecar_digest=selection.bootstrap_sidecar_digest, asset_root=root)
    attempts = []
    text = ("El propietario del proyecto Aurora es Luis Fernández." if mode == "unsupported_language"
            else "Lina repaired Orion. Daniel Wu owns the Juniper Landing project." if mode == "multi_mixed"
            else "Daniel Wu owns the Juniper Landing project." if mode == "primary_unavailable"
            else "Lina reparó Orion." if mode == "primary_lemma_es"
            else "Lina repaired Orion.")
    subject_quote = "Daniel Wu" if mode == "primary_unavailable" else "Lina"
    object_quote = "Juniper Landing" if mode == "primary_unavailable" else "Orion"
    anchor_quote = "owns" if mode == "primary_unavailable" else "reparó" if mode == "primary_lemma_es" else "repaired"
    def controlled_dispatch(_self, _request, *, permit):
        assert permit()
        segment = owned_segment_text(_request).strip()
        attempts.append(segment)
        if mode == "fallback":
            return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)
        multi_source = mode in {"multi_mixed", "unsupported_language"}
        actual_text = segment if multi_source else text
        actual_subject = ("Daniel Wu" if segment.startswith("Daniel") else "Lina") if multi_source else subject_quote
        actual_object = ("Juniper Landing" if segment.startswith("Daniel") else "Orion") if multi_source else object_quote
        actual_anchor = ("owns" if segment.startswith("Daniel") else "repaired") if multi_source else anchor_quote
        label = ("restored_equipment" if mode == "primary_inferred" else "repair" if mode == "primary_lemma"
                 else "reparar" if mode == "primary_lemma_es"
                 else actual_anchor)
        proposal = ProviderSemanticProposal(
            mentions=(
                ProviderMention(local_id="subject", mention_quote=actual_subject, mention_context_quote=actual_text,
                                proposed_type="interstellar equipment conservator"),
                ProviderMention(local_id="object", mention_quote=actual_object, mention_context_quote=actual_text,
                                proposed_type="antique orbital instrument"),
            ),
            facts=(ProviderFact(local_id="repair", predicate_id=label, subject_entity_ref="subject",
                                object=ProviderEntityObject(entity_ref="object"),
                                assertion_quote=actual_text, predicate_anchor_quote=actual_anchor,
                                polarity="positive", commitment="asserted"),), abstained=False,
        )
        response = json.dumps({
            "abstained": False,
            "mentions": [{"id": "subject", "quote": actual_subject, "context_quote": actual_text,
                          "type_label": "interstellar equipment conservator"},
                         {"id": "object", "quote": actual_object, "context_quote": actual_text,
                          "type_label": "antique orbital instrument"}],
            "relationships": [{"id": "repair", "label": label, "subject_id": "subject", "object_id": "object",
                               "assertion_quote": actual_text, "anchor_quote": actual_anchor,
                               "polarity": "positive", "commitment": "asserted", "attributed_to_id": None,
                               "temporal_quotes": []}],
            "literals": [], "action_states": [], "corrections": [], "retractions": [],
        }).encode()
        return ProjectAssertionDispatchResult("accepted", dispatched=True, proposal=proposal, response_bytes=response)
    monkeypatch.setattr(LunaOpenGraphTransport, "dispatch_once", controlled_dispatch)
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    factory, = entry_points(group="memorii.hermes.provider_service", name="installed")
    context = _context(tmp_path)
    binding = factory.load()(context, enable_ontology_observer=False)
    runtime = binding.completed_turn_runtime
    assert runtime is not None
    try:
        runtime.wait_for_idle()
        runtime.sync_completed_turn(
            user_content=text, assistant_content="Understood.",
            messages=[{"role": "user", "content": text, "timestamp": "2026-09-24T20:00:00Z"},
                      {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:00:01Z"}],
            session_id=context.session_id, authenticated_author_id=binding.absent_author_id,
            received_at=datetime.now(UTC),
        )
        try:
            if mode == "unsupported_language":
                with pytest.raises(RuntimeError, match="source language selection: unsupported"):
                    runtime.wait_for_idle(timeout=180)
            else:
                runtime.wait_for_idle(timeout=180)
        except RuntimeError as exc:
            found = [record.content.get("recovery_key_digest") for record in binding.service._memory_plane.list_records()
                     if record.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
                     and record.content.get("state") == "found"]
            summaries = []
            for key in found:
                replay = binding.service._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
                    recovery_key_digest=key,
                )
                if replay is not None:
                    payload = replay.source_normalization_request.proposal_run.proposal_payload
                    summaries.append(tuple((row.status, tuple(member.kind for member in row.operation_members))
                                           for row in payload.normalized_proposals))
            raise AssertionError(
                f"attempts={len(attempts)}; proposals={summaries}; recent retained-route failures={traces[-20:]}"
            ) from exc
        expected_attempts = (0 if mode == "unsupported_language" else 2 if mode == "multi_mixed"
                             else 1 if mode in {"primary_literal", "primary_lemma", "primary_lemma_es", "primary_unavailable"} else 3)
        assert len(attempts) == expected_attempts, traces[-30:]
        if mode == "multi_mixed":
            assert attempts == ["Lina repaired Orion.", "Daniel Wu owns the Juniper Landing project."]
        records = binding.service._semantic_atomic_store.semantic_replay_state().materialized_records
        claims = [item.record for item in records if item.record_kind == "claim_assertion"]
        assert len(claims) == (0 if mode in {"primary_unavailable", "unsupported_language"} else 1)
        if mode == "unsupported_language":
            retained = [record for record in binding.service._memory_plane.list_records()
                        if record.source_kind == "semantic_ingestion_source" and record.text == text]
            assert len(retained) == 1
            assert not binding.service._memory_plane.list_records(
                source_kind="semantic_ingestion_bootstrap_v3_recovery_index"
            )
        expected_label = "repair" if mode == "primary_lemma" else "reparar" if mode == "primary_lemma_es" else "repaired"
        if claims:
            assert claims[0].claim_identity.assertion_key_at_recording.slot.predicate_id == expected_label
        if mode in {"primary_inferred", "primary_unavailable", "multi_mixed"}:
            indexes = [record.content for record in binding.service._memory_plane.list_records()
                       if record.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"]
            found_indexes = [index for index in indexes if index.get("state") == "found"]
            assert len(found_indexes) == 1, (
                f"attempts={len(attempts)}; "
                f"states={[(row.get('state'), row.get(RECOVERY_DISPATCH_PROGRESS_FIELD)) for row in indexes]}; "
                f"traces={traces[-12:]}"
            )
            index, = found_indexes
            replay = binding.service._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
                recovery_key_digest=index["recovery_key_digest"],
            )
            assert replay is not None
            payload = replay.source_normalization_request.proposal_run.proposal_payload
            progress = validate_luna_recovery_publication(index[RECOVERY_DISPATCH_PROGRESS_FIELD], payload)
            assert progress is not None
            if mode == "multi_mixed":
                assert isinstance(progress, LunaRecoveryDispatchBatchV2)
                first, second = progress.segments
                assert first.dispatches == ("accepted",) and first.proposal is not None and first.proposal.origin == "luna"
                assert second.dispatches == ("qualification_unavailable",)
                assert second.proposal is not None and second.proposal.origin == "source_only"
                assert sorted(member.predicate_id for proposal in payload.normalized_proposals
                              for member in proposal.operation_members if member.kind == "fact") == ["repaired"]
            elif mode == "primary_unavailable":
                assert progress.proposal is not None
                assert progress.dispatches == ("qualification_unavailable",)
                assert progress.proposal.origin == "source_only" and progress.primary_evidence is None
                assert all(not proposal.operation_members for proposal in payload.normalized_proposals)
            else:
                assert progress.proposal is not None
                assert progress.dispatches == ("retryable_failure",) * 3
                assert progress.proposal.origin == "stanza" and progress.primary_evidence is None
                assert all(member.predicate_id != "restored_equipment"
                           for proposal in payload.normalized_proposals for member in proposal.operation_members
                           if member.kind == "fact")
    finally:
        failed = sys.exc_info()[0] is not None
        try:
            runtime.close(timeout=10)
        except RuntimeError:
            if not failed:
                raise
        threading.settrace(None)
    reopened = factory.load()(context, enable_ontology_observer=False)
    assert reopened.completed_turn_runtime is not None
    try:
        now = datetime.now(UTC)
        if mode == "unsupported_language":
            reopened.completed_turn_runtime.wait_for_idle(timeout=80)
            assert not attempts
            assert not any(item.record_kind == "claim_assertion" for item in
                           reopened.service._semantic_atomic_store.semantic_replay_state().materialized_records)
            assert any(record.source_kind == "semantic_ingestion_source" and record.text == text
                       for record in reopened.service._memory_plane.list_records())
            outcomes = reopened.service.reconcile_memory_evolution()
            assert any(outcome.failure_code == "source_language_unsupported" and not outcome.retryable
                       and outcome.status == "evolution_pending" for outcome in outcomes)
            supported = "Lina repaired Orion."
            reopened.completed_turn_runtime.sync_completed_turn(
                user_content=supported, assistant_content="Understood.",
                messages=[{"role": "user", "content": supported, "timestamp": "2026-09-24T20:01:00Z"},
                          {"role": "assistant", "content": "Understood.", "timestamp": "2026-09-24T20:01:01Z"}],
                session_id=context.session_id, authenticated_author_id=reopened.absent_author_id,
                received_at=datetime.now(UTC),
            )
            reopened.completed_turn_runtime.wait_for_idle(timeout=180)
            assert attempts == [supported]
            available = reopened.completed_turn_runtime.read_open_graph(
                request=OpenGraphReadRequest(predicate="repaired"), session_id=context.session_id,
                authenticated_author_id=reopened.absent_author_id, now=datetime.now(UTC),
            )
            assert available.status == "ok" and len(available.claims) == 1
            assert available.claims[0].quote == supported
            return
        if mode == "primary_unavailable":
            reopened.completed_turn_runtime.wait_for_idle(timeout=180)
            response = reopened.completed_turn_runtime.read_open_graph(
                request=OpenGraphReadRequest(predicate=anchor_quote), session_id=context.session_id,
                authenticated_author_id=reopened.absent_author_id, now=now,
            )
            assert response.status == "ok" and response.claims == ()
            assert len(attempts) == 1
            assert not any(item.record_kind == "claim_assertion" for item in
                           reopened.service._semantic_atomic_store.semantic_replay_state().materialized_records)
            index, = (record.content for record in reopened.service._memory_plane.list_records()
                      if record.source_kind == "semantic_ingestion_bootstrap_v3_recovery_index"
                      and record.content.get("state") == "found")
            replay = reopened.service._semantic_atomic_store.reload_bootstrap_recovery_replay_v3(
                recovery_key_digest=index["recovery_key_digest"],
            )
            assert replay is not None
            progress = validate_luna_recovery_publication(
                index[RECOVERY_DISPATCH_PROGRESS_FIELD], replay.source_normalization_request.proposal_run.proposal_payload,
            )
            assert progress is not None and progress.dispatches == ("qualification_unavailable",)
            return
        response = reopened.completed_turn_runtime.read_open_graph(
            request=OpenGraphReadRequest(predicate=expected_label), session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=now,
        )
        assert response.status == "ok" and len(response.claims) == 1
        expected_quote = ("Lina repaired Orion." if mode == "multi_mixed" else
                          text if mode in {"primary_literal", "primary_lemma", "primary_lemma_es"} else text[:-1])
        assert response.claims[0].quote == expected_quote
        assert (response.claims[0].quote_start, response.claims[0].quote_end) == (0, len(expected_quote))
        assert response.claims[0].quote == text[response.claims[0].quote_start:response.claims[0].quote_end]
        if mode == "primary_literal":
            assert response.claims[0].subject.proposed_type == "interstellar equipment conservator"
            assert response.claims[0].object.proposed_type == "antique orbital instrument"
            assert response.claims[0].subject.type_status == response.claims[0].object.type_status == "unverified"
        if mode in {"primary_inferred", "multi_mixed"}:
            original = reopened.completed_turn_runtime.read_open_graph(
                request=OpenGraphReadRequest(predicate="owns" if mode == "multi_mixed" else "restored_equipment"),
                session_id=context.session_id,
                authenticated_author_id=reopened.absent_author_id, now=now,
            )
            assert original.status == "ok" and original.claims == ()
        rendered = reopened.completed_turn_runtime.prefetch(
            query="Lina Orion", session_id=context.session_id,
            authenticated_author_id=reopened.absent_author_id, now=now,
        )
        assert ("Lina repaired Orion." if mode == "multi_mixed" else text) in rendered
        assert len(attempts) == expected_attempts
    finally:
        reopened.completed_turn_runtime.close(timeout=10)

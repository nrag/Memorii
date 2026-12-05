"""Contract checks for the installed extraction evaluation runner."""

import json
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import run_extraction_evals as runner
from memorii.core.semantic_ingestion.contracts import (
    BootstrapProposalActionRoleBindingV3,
    BootstrapProposalActionRoleParticipantV3,
    BootstrapProposalActionStateV3,
    BootstrapProposalCorrectionV3,
    BootstrapProposalEntityObjectV3,
    BootstrapProposalEvidenceItemV3,
    BootstrapProposalFactV3,
    BootstrapProposalMentionV3,
    BootstrapProposalRetractionV3,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaResponsesSdkError,
)


def test_nominal_date_config_uses_typed_selected_language_packs(tmp_path, monkeypatch):
    from tests.unit.core.semantic_ingestion.test_source_nominal_date_observation import (
        _case,
    )

    _, _, _, pack = _case(noun="milestone")
    data = pack.model_dump(mode="json", exclude={"schema_version", "pack_digest"})
    path = tmp_path / "nominal-date.json"
    path.write_text(json.dumps({"language_packs": [data]}))
    monkeypatch.setattr("memorii.integrations.hermes_local_authority.select_local_source_nominal_date_capability",
                        lambda *, hermes_home, language_packs: (hermes_home, language_packs))
    home, packs = runner._stage_source_nominal_date_profile(config_path=path, home=tmp_path)
    assert home == tmp_path and packs == (pack,)
    path.write_text(json.dumps({"language_packs": [{**data, "unexpected": True}]}))
    with pytest.raises(ValueError, match="requires language"):
        runner._stage_source_nominal_date_profile(config_path=path, home=tmp_path)


def test_new_evaluation_selections_require_their_base_capabilities(tmp_path):
    common = dict(mode="fallback", assets=tmp_path, output=tmp_path / "out.json", limit=1, key=None)
    with pytest.raises(ValueError, match="event facts require"):
        runner.evaluate(**common, event_facts=True)
    with pytest.raises(ValueError, match="nominal date config requires"):
        runner.evaluate(**common, source_nominal_date_config=tmp_path / "config.json")


def test_scoped_event_role_graph_scoring_uses_committed_claims_and_exact_offsets():
    text = "Amir will handle the vendor call."
    quote = text[:-1]
    event_start = text.index("handle")
    event = SimpleNamespace(mention="handle", mention_start=event_start, mention_end=event_start + 6)
    claims = tuple(SimpleNamespace(claim_id=role, predicate=role, quote=quote, quote_start=0, quote_end=len(quote),
        subject=event, object=SimpleNamespace(mention=value, mention_start=text.index(value),
                                              mention_end=text.index(value) + len(value)))
                   for role, value in (("actor", "Amir"), ("target", "vendor call")))
    edges, unresolved = runner._scoped_read_edges(text=text, claims=claims)
    assert not unresolved
    assert {(edge.predicate, edge.subject.text, edge.object.text, edge.citation.text) for edge in edges} == {
        ("actor", "handle", "Amir", quote), ("target", "handle", "vendor call", quote)}


def test_open_scoped_read_scores_exact_quotes_and_refuses_ambiguous_spans():
    text = "Lina repaired Orion. Lina thanked Orion."
    claim = SimpleNamespace(
        claim_id="one", predicate="repaired", quote="Lina repaired Orion", quote_start=0, quote_end=19,
        subject=SimpleNamespace(mention="Lina"), object=SimpleNamespace(mention="Orion"),
    )
    edges, unresolved = runner._scoped_read_edges(text=text, claims=(claim,))
    assert not unresolved
    edge, = edges
    assert (edge.subject.start, edge.object.start, edge.citation.text) == (0, 14, "Lina repaired Orion")
    ambiguous = SimpleNamespace(**{**vars(claim), "quote": text, "quote_end": len(text)})
    assert runner._scoped_read_edges(text=text, claims=(ambiguous,)) == (
        set(), [{"claim_id": "one", "reason": "entity_span_not_unique_in_citation"}],
    )
    bad = SimpleNamespace(**{**vars(claim), "quote_end": 18})
    with pytest.raises(ValueError, match="citation outside the source"):
        runner._scoped_read_edges(text=text, claims=(bad,))


def test_open_scoped_read_uses_verified_offsets_for_repeated_mentions():
    text = "Friday precedes Friday."
    claim = SimpleNamespace(
        claim_id="calendar", predicate="precedes", quote=text[:-1], quote_start=0, quote_end=len(text) - 1,
        subject=SimpleNamespace(mention="Friday", mention_start=0, mention_end=6),
        object=SimpleNamespace(mention="Friday", mention_start=16, mention_end=22),
    )
    edges, unresolved = runner._scoped_read_edges(text=text, claims=(claim,))
    assert not unresolved
    edge, = edges
    assert (edge.subject.start, edge.subject.end, edge.object.start, edge.object.end) == (0, 6, 16, 22)
    forged = SimpleNamespace(**{
        **vars(claim), "object": SimpleNamespace(mention="Friday", mention_start=16, mention_end=23),
    })
    with pytest.raises(ValueError, match="endpoint outside the source citation"):
        runner._scoped_read_edges(text=text, claims=(forged,))


def test_open_scoped_read_scores_typed_date_from_its_verified_source_span():
    text = "Lina scheduled 2027-12-04."
    claim = SimpleNamespace(claim_id="date", predicate="scheduled", quote=text[:-1], quote_start=0,
        quote_end=len(text) - 1, subject=SimpleNamespace(mention="Lina", mention_start=0, mention_end=4),
        object=SimpleNamespace(kind="literal", quote="2027-12-04", start=15, end=25))
    edges, unresolved = runner._scoped_read_edges(text=text, claims=(claim,))
    assert not unresolved
    edge, = edges
    assert (edge.object.text, edge.object.start, edge.object.end) == ("2027-12-04", 15, 25)
    claim.object.end = 24
    with pytest.raises(ValueError, match="endpoint outside"):
        runner._scoped_read_edges(text=text, claims=(claim,))


def test_open_scoped_read_does_not_guess_incomplete_or_wrong_offsets():
    text = "The handoff preceded Friday."
    claim = SimpleNamespace(
        claim_id="event", predicate="preceded", quote=text[:-1], quote_start=0, quote_end=len(text) - 1,
        subject=SimpleNamespace(mention="handoff", mention_start=4, mention_end=None),
        object=SimpleNamespace(mention="Friday", mention_start=20, mention_end=26),
    )
    with pytest.raises(ValueError, match="endpoint outside the source citation"):
        runner._scoped_read_edges(text=text, claims=(claim,))


@pytest.mark.parametrize("selected_nominal", [False, True])
@pytest.mark.parametrize("partial_sources", [False, True])
def test_open_e2e_isolation_retains_failed_case_and_started_attempts(tmp_path, monkeypatch, selected_nominal, partial_sources):
    dataset = tmp_path / "notes.jsonl"
    dataset.write_bytes(b"\n".join(runner.LABELS.read_bytes().splitlines()[:2]) + b"\n")
    config = tmp_path / "config.json"
    config.write_text("{}")
    nominal = tmp_path / "nominal.json" if selected_nominal else None
    if nominal is not None:
        nominal.write_text("{}")
    sentence = tmp_path / "sentence" if partial_sources else None
    sentence_policy = tmp_path / "sentence-policy.json" if partial_sources else None
    if sentence_policy is not None:
        sentence_policy.write_text("{}")

    def case(*, case_index, output, attempt_log, **kwargs):
        assert kwargs["nominal_config"] == nominal
        assert kwargs["partial_sources"] is partial_sources
        attempt_log.write_text('{"source_id":"controlled","model":"controlled"}\n')
        if case_index == 1:
            raise RuntimeError("controlled case failure")
        note = runner.LabeledNote.model_validate_json(dataset.read_bytes().splitlines()[0])
        row = {"id": note.id, "language": note.language, "origin": "source_only", "provider_attempts": 1,
               "expected_edges": 1, "expected_entities": 2, "matched_entities": 0, "matched_directed_edges": 0,
               "matched_exact_citations": 0, "proposed_edges": [], "proposed_entities": [],
               "new_committed_claims": 0, "scoped_read": {"status": "ok", "claims": []},
               "scoped_read_unresolved": [], "scoped_read_matched_directed_edges": 0,
               "scoped_read_matched_exact_citations": 0}
        output.write_text(json.dumps({"cases": [row]}))

    monkeypatch.setattr(runner, "evaluate", case)
    report = runner.evaluate_isolated(
        mode="fallback", assets=tmp_path, output=tmp_path / "result.json", limit=None, key=None,
        model="controlled", dataset=dataset, dataset_sha256=sha256(dataset.read_bytes()).hexdigest(),
        open_profile_config=config,
        nominal_config=nominal,
        sentence_assets=sentence, sentence_policy=sentence_policy, partial_sources=partial_sources,
    )
    assert not report["complete"] and not report["selected_cases_completed"]
    assert report["all_cases_attempted"] and report["failed_cases"] == 1 and len(report["cases"]) == 2
    assert report["cases"][1]["origin"] == "case_process_failed"
    assert "case process exited" in report["cases"][1]["failure"]
    assert report["scripted_provider_calls"] is None
    assert (report["provider_calls_lower_bound"], report["provider_calls_upper_bound"]) == (1, 2)
    assert report["summary"]["all"]["provider_attempts"] is None
    assert report["nominal_config_sha256"] == (sha256(nominal.read_bytes()).hexdigest() if nominal else None)
    assert report["partial_sources_selected"] is partial_sources
    assert report["scoped_read_summary"]["ok_notes"] == 1


def test_isolated_report_counts_captured_production_failure(tmp_path, monkeypatch):
    dataset = tmp_path / "notes.jsonl"
    dataset.write_bytes(runner.LABELS.read_bytes().splitlines()[0] + b"\n")
    config = tmp_path / "config.json"
    config.write_text("{}")

    def case(*, output, **kwargs):
        note = runner.LabeledNote.model_validate_json(dataset.read_bytes())
        row = {"id": note.id, "language": note.language, "origin": "unavailable", "failure": "production failure",
               "provider_attempts": 0, "expected_edges": 1, "expected_entities": 2, "matched_entities": 0,
               "matched_directed_edges": 0, "matched_exact_citations": 0, "proposed_edges": [],
               "proposed_entities": [], "new_committed_claims": 0, "scoped_read": None,
               "scoped_read_unresolved": [], "scoped_read_matched_directed_edges": 0,
               "scoped_read_matched_exact_citations": 0}
        output.write_text(json.dumps({"cases": [row]}))

    monkeypatch.setattr(runner, "evaluate", case)
    report = runner.evaluate_isolated(
        mode="fallback", assets=tmp_path, output=tmp_path / "result.json", limit=None, key=None,
        model="controlled", dataset=dataset, dataset_sha256=sha256(dataset.read_bytes()).hexdigest(),
        open_profile_config=config,
    )
    assert report["all_cases_attempted"] and report["failed_cases"] == 1
    assert not report["complete"] and not report["selected_cases_completed"]


def test_isolated_timeout_is_configurable_and_reported_as_failure(tmp_path, monkeypatch):
    dataset = tmp_path / "notes.jsonl"
    dataset.write_bytes(runner.LABELS.read_bytes().splitlines()[0] + b"\n")
    config = tmp_path / "config.json"
    config.write_text("{}")
    timeouts = []

    class TimedOutProcess:
        exitcode = None
        alive = True

        def start(self):
            pass

        def join(self, timeout):
            timeouts.append(timeout)

        def is_alive(self):
            return self.alive

        def terminate(self):
            self.alive = False
            self.exitcode = -15

    monkeypatch.setattr(runner.multiprocessing, "get_context", lambda _: SimpleNamespace(
        Process=lambda **_: TimedOutProcess(),
    ))
    report = runner.evaluate_isolated(
        mode="fallback", assets=tmp_path, output=tmp_path / "result.json", limit=None, key=None,
        model="controlled", dataset=dataset, dataset_sha256=sha256(dataset.read_bytes()).hexdigest(),
        open_profile_config=config, case_timeout=31,
    )
    assert timeouts[0] == 31
    assert report["failed_cases"] == 1 and not report["complete"]
    assert "exceeded 31 seconds" in report["cases"][0]["failure"]


def test_typed_preparation_unresolved_requires_exact_admitted_source_and_fence(monkeypatch):
    from memorii.core.memory_evolution import admission as admission_module
    from memorii.core.memory_evolution import atomic_store
    from memorii.core.semantic_ingestion.source_preparation import (
        DetectedLanguageSelectionError,
    )

    admission = SimpleNamespace(source_id="source:one", source_digest="a" * 64,
                                operation_fence_binding=SimpleNamespace(operation_id="operation:one"))
    work = SimpleNamespace(admitted=SimpleNamespace(normalization_inputs=SimpleNamespace(source_admissions=(admission,))))
    source = SimpleNamespace(source_kind="semantic_ingestion_source")
    plane = SimpleNamespace(get_record=lambda source_id: source if source_id == admission.source_id else None)
    store = SimpleNamespace(_required_control_record=lambda fence: fence)
    monkeypatch.setattr(admission_module, "source_admission_source_digest", lambda _: admission.source_digest)
    monkeypatch.setattr(atomic_store, "_control_from_record", lambda _: SimpleNamespace(state="preplanning"))
    errors = [(DetectedLanguageSelectionError("unsupported"), work)]
    result = runner._preparation_unresolved(errors=errors, plane=plane, store=store, found=[], attempt_count=0)
    assert result == {"kind": "language", "status": "unsupported", "source_id": "source:one",
                      "operation_id": "operation:one", "terminal": False}
    assert runner._preparation_unresolved(errors=errors, plane=plane, store=store, found=[], attempt_count=1) is None
    assert runner._preparation_unresolved(errors=errors, plane=plane, store=store, found=[object()], attempt_count=0) is None
    monkeypatch.setattr(atomic_store, "_control_from_record", lambda _: SimpleNamespace(state="terminal"))
    assert runner._preparation_unresolved(errors=errors, plane=plane, store=store, found=[], attempt_count=0) is None
    monkeypatch.setattr(atomic_store, "_control_from_record", lambda _: SimpleNamespace(state="preplanning"))
    monkeypatch.setattr(admission_module, "source_admission_source_digest", lambda _: "b" * 64)
    assert runner._preparation_unresolved(errors=errors, plane=plane, store=store, found=[], attempt_count=0) is None


def test_worker_capture_reraises_original_error_so_hermes_can_recover():
    captured = []
    original = RuntimeError("transient")
    work = object()

    def process(_work):
        raise original

    wrapped = runner._capture_worker_process(process, captured)
    with pytest.raises(RuntimeError) as result:
        wrapped(work)
    assert result.value is original
    assert captured == [(original, work)]


def test_fallback_runner_restores_provider_module_and_environment_on_failure(tmp_path, monkeypatch):
    original_sdk = ModuleType("openai")
    monkeypatch.setitem(sys.modules, "openai", original_sdk)
    monkeypatch.setenv("OPENAI_API_KEY", "original-test-value")
    monkeypatch.setattr(runner, "authorize_local_level2", lambda **_: None)

    def unavailable(*_args):
        raise RuntimeError("controlled missing assets")

    monkeypatch.setattr(runner, "_stage_assets", unavailable)
    with pytest.raises(RuntimeError, match="controlled missing assets"):
        runner.evaluate(mode="fallback", assets=tmp_path, output=tmp_path / "output.json", limit=1, key=None)
    assert sys.modules["openai"] is original_sdk
    assert os.environ["OPENAI_API_KEY"] == "original-test-value"


@pytest.mark.parametrize("level", ["class", "e2e"])
@pytest.mark.parametrize(("mode", "selected", "network"), [
    ("fallback", "open-fallback", "--network"),
    ("live", "open-live", "-it"),
    ("project-fallback", "fallback", "--network"),
])
def test_shell_default_selects_open_profile_and_project_is_explicit(tmp_path, level, mode, selected, network):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    docker = fake_bin / "docker"
    docker.write_text('#!/bin/sh\nif [ "$1" = image ]; then exit 0; fi\nprintf "%s\\n" "$@" > "$DOCKER_ARGUMENT_LOG"\n')
    docker.chmod(0o755)
    results = tmp_path / "results"
    args_path = tmp_path / "docker-args"
    env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}", DOCKER_ARGUMENT_LOG=str(args_path),
               MEMORII_OPEN_GRAPH_CONFIG="/controlled/config", MEMORII_OPEN_GRAPH_ASSETS="/controlled/assets",
               MEMORII_SPACY_PYTHON="/controlled/spacy", MEMORII_FASTTEXT_PYTHON="/controlled/fasttext",
               MEMORII_NUMPY1_PYTHON="/controlled/numpy")
    env.pop("MEMORII_EXTRACTION_DATASET", None)
    env.pop("MEMORII_EXTRACTION_DATASET_SHA256", None)
    wrapper = Path(__file__).with_name("run_extraction_evals.sh")
    subprocess.run([str(wrapper), level, mode, str(results)], env=env, check=True, capture_output=True, text=True)
    arguments = args_path.read_text().splitlines()
    assert selected in arguments and network in arguments
    assert ("run_class_extraction_evals.py" if level == "class" else "run_extraction_evals.py") in arguments
    if selected == "open-fallback":
        assert "none" in arguments and "-it" not in arguments


@pytest.mark.parametrize("level", ["class", "e2e"])
def test_shell_open_default_explains_missing_asset_configuration(tmp_path, level):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    docker = fake_bin / "docker"
    docker.write_text("#!/bin/sh\nexit 0\n")
    docker.chmod(0o755)
    env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}")
    for name in ("MEMORII_OPEN_GRAPH_CONFIG", "MEMORII_OPEN_GRAPH_ASSETS", "MEMORII_SPACY_PYTHON",
                 "MEMORII_FASTTEXT_PYTHON", "MEMORII_NUMPY1_PYTHON", "MEMORII_EXTRACTION_DATASET",
                 "MEMORII_EXTRACTION_DATASET_SHA256"):
        env.pop(name, None)
    wrapper = Path(__file__).with_name("run_extraction_evals.sh")
    result = subprocess.run([str(wrapper), level, "fallback", str(tmp_path / "results")], env=env,
                            capture_output=True, text=True)
    assert result.returncode == 2
    assert "Set MEMORII_OPEN_GRAPH_CONFIG for the open graph profile" in result.stderr


def test_sentence_profile_stages_only_explicit_assets_and_policy(tmp_path, monkeypatch):
    import run_extraction_evals as runner
    from memorii.integrations import hermes_local_authority

    assets = tmp_path / "assets"
    for relative in ("model/config.json", "tokenizer/tokenizer.json"):
        path = assets / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(relative)
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"split_threshold_ppm": 500000, "uncertainty_floor_ppm": 25000,
                                  "max_parent_characters": 4096, "max_sentence_characters": 2048}))
    calls = []
    monkeypatch.setattr(hermes_local_authority, "select_local_model_sentence_profile",
                        lambda **kwargs: calls.append(kwargs) or "selected")
    selection = object()
    assert runner._stage_sentence_profile(assets=assets, policy_path=policy, home=tmp_path,
                                          base_selection=selection) == "selected"
    assert calls[0]["base_selection"] is selection
    assert calls[0]["model_directory"] == "sentence/model"
    assert calls[0]["split_threshold_ppm"] == 500000
    root = tmp_path / "memorii" / "open-graph-assets" / "sentence"
    assert (root / "model/config.json").read_text() == "model/config.json"
    assert (root / "tokenizer/tokenizer.json").read_text() == "tokenizer/tokenizer.json"


def test_nominal_profile_stages_assets_and_uses_production_enrollment(tmp_path, monkeypatch):
    from memorii.integrations import hermes_local_authority

    assets = tmp_path / "assets"
    assets.mkdir()
    for relative in ("wordnet", "omw", "nomlex", "role/config.json"):
        path = assets / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(relative)
    config = tmp_path / "nominal.json"
    def item(path):
        return {"relative_path": path, "sha256": sha256(path.encode()).hexdigest()}
    config.write_text(json.dumps({"wordnet": item("wordnet"), "multilingual": item("omw"),
        "nomlex": item("nomlex"), "role_model_relative_path": "role", "role_model_fingerprint": "a" * 64,
        "language_packs": [{"language": "en", "index_kind": "wordnet_direct"}]}))
    calls = []
    monkeypatch.setattr(hermes_local_authority, "select_local_nominal_capability",
                        lambda **kwargs: calls.append(kwargs) or "selected")
    assert runner._stage_nominal_profile(config_path=config, assets=assets, home=tmp_path) == "selected"
    assert calls[0]["hermes_home"] == tmp_path
    assert calls[0]["config"].language_packs[0].language == "en"
    assert (tmp_path / "memorii/open-graph-assets/role/config.json").read_text() == "role/config.json"
    payload = json.loads(config.read_text())
    payload["role_model_relative_path"] = "../outside"
    config.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="relative"):
        runner._stage_nominal_profile(config_path=config, assets=assets, home=tmp_path)


@pytest.mark.parametrize("level", ["class", "e2e"])
def test_shell_forwards_nominal_capability_to_both_runners(tmp_path, level):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    docker = fake_bin / "docker"
    docker.write_text('#!/bin/sh\nif [ "$1" = image ]; then exit 0; fi\nprintf "%s\\n" "$@" > "$DOCKER_ARGUMENT_LOG"\n')
    docker.chmod(0o755)
    args_path = tmp_path / "docker-args"
    env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}", DOCKER_ARGUMENT_LOG=str(args_path),
               MEMORII_OPEN_GRAPH_CONFIG="/controlled/config", MEMORII_OPEN_GRAPH_ASSETS="/controlled/assets",
               MEMORII_SPACY_PYTHON="/controlled/spacy", MEMORII_FASTTEXT_PYTHON="/controlled/fasttext",
               MEMORII_NUMPY1_PYTHON="/controlled/numpy", MEMORII_NOMINAL_CONFIG="/controlled/nominal.json",
               MEMORII_NOMINAL_PYTHON="/controlled/nominal-runtime", MEMORII_EXTRACTION_LIMIT="1")
    for name in ("MEMORII_EXTRACTION_DATASET", "MEMORII_EXTRACTION_DATASET_SHA256", "MEMORII_SENTENCE_ASSETS",
                 "MEMORII_SENTENCE_POLICY", "MEMORII_SENTENCE_PYTHON", "MEMORII_SENTENCE_COMPAT_PYTHON"):
        env.pop(name, None)
    wrapper = Path(__file__).with_name("run_extraction_evals.sh")
    subprocess.run([str(wrapper), level, "fallback", str(tmp_path / "results")], env=env,
                   check=True, capture_output=True, text=True)
    arguments = args_path.read_text().splitlines()
    assert "MEMORII_NOMINAL_ENABLED=1" in arguments
    assert "PYTHONPATH=/language-numpy:/language-fasttext:/language-spacy:/nominal-python" in arguments
    assert "type=bind,source=/controlled/nominal.json,target=/nominal-config.json,readonly" in arguments
    assert "--nominal-config /nominal-config.json" in "\n".join(arguments)
    assert "MEMORII_EXTRACTION_LIMIT" in arguments and '--limit "$MEMORII_EXTRACTION_LIMIT"' in "\n".join(arguments)


@pytest.mark.parametrize("level", ["class", "e2e"])
def test_shell_forwards_sentence_capability_to_both_runners(tmp_path, level):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    docker = fake_bin / "docker"
    docker.write_text('#!/bin/sh\nif [ "$1" = image ]; then exit 0; fi\nprintf "%s\\n" "$@" > "$DOCKER_ARGUMENT_LOG"\n')
    docker.chmod(0o755)
    args_path = tmp_path / "docker-args"
    env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}", DOCKER_ARGUMENT_LOG=str(args_path),
               MEMORII_OPEN_GRAPH_CONFIG="/controlled/config", MEMORII_OPEN_GRAPH_ASSETS="/controlled/assets",
               MEMORII_SPACY_PYTHON="/controlled/spacy", MEMORII_FASTTEXT_PYTHON="/controlled/fasttext",
               MEMORII_NUMPY1_PYTHON="/controlled/numpy", MEMORII_SENTENCE_ASSETS="/controlled/sentence",
               MEMORII_SENTENCE_POLICY="/controlled/policy", MEMORII_SENTENCE_PYTHON="/controlled/runtime")
    env.pop("MEMORII_EXTRACTION_DATASET", None)
    env.pop("MEMORII_EXTRACTION_DATASET_SHA256", None)
    wrapper = Path(__file__).with_name("run_extraction_evals.sh")
    subprocess.run([str(wrapper), level, "fallback", str(tmp_path / "results")], env=env,
                   check=True, capture_output=True, text=True)
    arguments = args_path.read_text().splitlines()
    assert "MEMORII_SENTENCE_ENABLED=1" in arguments
    assert "PYTHONPATH=/language-numpy:/language-fasttext:/language-spacy:/sentence-python" in arguments
    assert "type=bind,source=/controlled/sentence,target=/sentence-assets,readonly" in arguments


@pytest.mark.parametrize("level", ["class", "e2e"])
def test_shell_selects_partial_sources_only_for_e2e(tmp_path, level):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    docker = fake_bin / "docker"
    docker.write_text('#!/bin/sh\nif [ "$1" = image ]; then exit 0; fi\nprintf "%s\\n" "$@" > "$DOCKER_ARGUMENT_LOG"\n')
    docker.chmod(0o755)
    args_path = tmp_path / "docker-args"
    env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}", DOCKER_ARGUMENT_LOG=str(args_path),
               MEMORII_OPEN_GRAPH_CONFIG="/controlled/config", MEMORII_OPEN_GRAPH_ASSETS="/controlled/assets",
               MEMORII_SPACY_PYTHON="/controlled/spacy", MEMORII_FASTTEXT_PYTHON="/controlled/fasttext",
               MEMORII_NUMPY1_PYTHON="/controlled/numpy", MEMORII_SENTENCE_ASSETS="/controlled/sentence",
               MEMORII_SENTENCE_POLICY="/controlled/policy", MEMORII_SENTENCE_PYTHON="/controlled/runtime",
               MEMORII_PARTIAL_SOURCES="1")
    for key in ("MEMORII_EXTRACTION_DATASET", "MEMORII_EXTRACTION_DATASET_SHA256"):
        env.pop(key, None)
    wrapper = Path(__file__).with_name("run_extraction_evals.sh")
    subprocess.run([str(wrapper), level, "fallback", str(tmp_path / "results")], env=env,
                   check=True, capture_output=True, text=True)
    arguments = args_path.read_text().splitlines()
    assert ("MEMORII_PARTIAL_SOURCES=1" in arguments) is (level == "e2e")


def test_partial_sources_require_the_sentence_profile(tmp_path):
    with pytest.raises(ValueError, match="partial sources require"):
        runner.evaluate_isolated(mode="fallback", assets=tmp_path, output=tmp_path / "result.json", limit=None,
            key=None, model="controlled", dataset=None, dataset_sha256=None, open_profile_config=tmp_path / "open.json",
            partial_sources=True)
    program = Path(__file__).with_name("run_extraction_evals.py")
    result = subprocess.run([sys.executable, str(program), "--mode", "fallback", "--assets", str(tmp_path),
        "--open-profile-config", str(tmp_path / "open.json"), "--output", str(tmp_path / "result.json"),
        "--partial-sources"], capture_output=True, text=True, check=False)
    assert result.returncode == 2 and "--partial-sources requires the sentence profile" in result.stderr


@pytest.mark.parametrize("script", ["run_class_extraction_evals.py", "run_extraction_evals.py"])
def test_installed_guard_rejects_source_checkout(tmp_path, script):
    program = Path(__file__).with_name(script)
    repo = Path(__file__).resolve().parents[2]
    env = dict(os.environ, MEMORII_REQUIRE_INSTALLED="1", PYTHONPATH=str(repo / "memorii"))
    result = subprocess.run([sys.executable, str(program), "--help"], cwd=tmp_path, env=env,
                            capture_output=True, text=True)
    assert result.returncode != 0
    assert "evaluation requires memorii from the installed Python package" in result.stderr


@pytest.mark.parametrize("script", ["run_class_extraction_evals.py", "run_extraction_evals.py"])
@pytest.mark.parametrize(("option", "message"), [
    (("--event-facts",), "--event-facts requires --event-state-config"),
    (("--source-nominal-date-config", "nominal.json"), "--source-nominal-date-config requires --source-literal-dates"),
])
def test_new_direct_cli_options_require_selected_base(tmp_path, script, option, message):
    program = Path(__file__).with_name(script)
    result = subprocess.run([sys.executable, str(program), "--mode", "fallback", "--assets", str(tmp_path),
        "--open-profile-config", str(tmp_path / "open.json"), "--output", str(tmp_path / "result.json"), *option],
        capture_output=True, text=True, check=False)
    assert result.returncode == 2 and message in result.stderr


@pytest.mark.parametrize("script", ["run_class_extraction_evals.py", "run_extraction_evals.py"])
def test_direct_cli_requires_sentence_assets_and_policy_together(tmp_path, script):
    program = Path(__file__).with_name(script)
    result = subprocess.run([sys.executable, str(program), "--mode", "fallback", "--assets", str(tmp_path),
                             "--open-profile-config", str(tmp_path / "open.json"), "--sentence-assets", str(tmp_path),
                             "--output", str(tmp_path / "result.json")], capture_output=True, text=True)
    assert result.returncode == 2
    assert "sentence assets and policy must be supplied together" in result.stderr


@pytest.mark.parametrize("script", ["run_class_extraction_evals.py", "run_extraction_evals.py"])
def test_direct_cli_never_silently_selects_the_project_profile(tmp_path, script):
    program = Path(__file__).with_name(script)
    result = subprocess.run([sys.executable, str(program), "--mode", "fallback", "--assets", str(tmp_path),
                             "--output", str(tmp_path / "result.json")], capture_output=True, text=True)
    assert result.returncode == 2
    assert "supply --open-profile-config for V2, or explicitly select --project-profile" in result.stderr


def _reference(start, end):
    return SimpleNamespace(projection_span=SimpleNamespace(start=start, end=end))


def _mention(source, quote, kind, digest):
    start = source.index(quote)
    return BootstrapProposalMentionV3.model_construct(
        mention_quote=quote, mention_span=_reference(start, start + len(quote)),
        proposed_type=kind, mention_digest=digest,
    )


def _evidence(source, quote):
    start = source.index(quote)
    return BootstrapProposalEvidenceItemV3.model_construct(
        quote=quote, span=_reference(start, start + len(quote)),
    )


def test_labeled_note_accepts_unseen_types_and_relations_with_source_validation(tmp_path):
    source = "Orion sponsors the festival."
    note = {
        "id": "open-label", "split": "validation", "language": "fr", "text": source,
        "expected": {
            "entities": [
                {"id": "one", "type": "patron", "mention": {"text": "Orion", "start": 0, "end": 5}},
                {"id": "two", "type": "festival", "mention": {"text": "festival", "start": 19, "end": 27}},
            ],
            "relationships": [{
                "predicate": "sponsors", "subject_id": "one", "object_id": "two",
                "evidence": {"text": source[:-1], "start": 0, "end": 27},
            }],
        },
    }
    parsed = runner.LabeledNote.model_validate(note)
    assert {edge.predicate for edge in runner.gold_edges(parsed)} == {"sponsors"}
    note["expected"]["relationships"][0].update({
        "polarity": "negative", "commitment": "reported", "attributed_to_id": "one",
    })
    edge, = runner.gold_edges(runner.LabeledNote.model_validate(note))
    assert (edge.polarity, edge.commitment, edge.attributed_to.text) == ("negative", "reported", "Orion")
    data = (json.dumps(note) + "\n").encode()
    path = tmp_path / "new-graphs.jsonl"
    path.write_bytes(data)
    notes, digest = runner.load_labeled_notes(dataset=path, dataset_sha256=sha256(data).hexdigest())
    assert len(notes) == 1 and digest == sha256(data).hexdigest()
    with pytest.raises(ValueError, match="supplied together"):
        runner.load_labeled_notes(dataset=path)
    with pytest.raises(ValueError, match="dataset digest"):
        runner.load_labeled_notes(dataset=path, dataset_sha256="0" * 64)
    note["expected"]["entities"][0]["mention"]["text"] = "Wrong"
    with pytest.raises(ValueError, match="mention must match"):
        runner.LabeledNote.model_validate(note)


def test_general_facts_preserve_unknown_types_and_correction_replacement():
    source = "Ada joined Team Arbor."
    person = _mention(source, "Ada", "Person", "person")
    team = _mention(source, "Team Arbor", "Team", "team")
    untyped = _mention(source, "joined", None, "untyped")
    fact = BootstrapProposalFactV3.model_construct(
        predicate_id="member_of", subject_mention_digest="person",
        object=BootstrapProposalEntityObjectV3.model_construct(kind="entity", mention_digest="team"),
        assertion=_evidence(source, source[:-1]), temporal_qualifiers=(), polarity="positive",
        commitment="asserted", attributed_to_mention_digest=None,
    )
    correction = BootstrapProposalCorrectionV3.model_construct(replacement_fact=fact)
    proposal = SimpleNamespace(mentions=(person, team, untyped), operation_members=(correction,))
    payload = SimpleNamespace(normalized_proposals=(proposal,))

    unscored_operations = []
    edges = runner._proposal_edges(payload, unscored_literals=[], unscored_operations=unscored_operations)
    assert {edge.predicate for edge in edges} == {"member_of"}
    edge, = edges
    assert (edge.subject.text, edge.object.text, edge.citation.text) == ("Ada", "Team Arbor", source[:-1])
    assert {kind for kind, _ in runner._proposal_entities(payload)} == {"person", "team", "unknown"}
    assert unscored_operations == [{"kind": "correction", "reason": "corrected_target_not_scored"}]


def test_retraction_is_reported_without_pretending_its_correctness_is_known():
    retraction = BootstrapProposalRetractionV3.model_construct(kind="retraction")
    payload = SimpleNamespace(normalized_proposals=(SimpleNamespace(mentions=(), operation_members=(retraction,)),))
    unscored_operations = []
    assert runner._proposal_edges(payload, unscored_literals=[], unscored_operations=unscored_operations) == set()
    assert unscored_operations == [{"kind": "retraction", "reason": "operation_not_scored"}]
    row = {
        "language": "en", "origin": "luna", "provider_attempts": 1, "expected_edges": 1,
        "proposed_edges": [{"predicate": "owner"}], "unscored_operations": unscored_operations,
        "expected_entities": 0, "proposed_entities": [], "matched_entities": 0,
        "matched_directed_edges": 1, "matched_exact_citations": 1, "new_committed_claims": 0,
    }
    summary = runner._summary([row])["all"]
    assert summary["directed_precision"] == 1 and summary["unscored_operations"] == 1
    assert summary["operation_correctness"] is None
    assert "relationship edges only" in summary["directed_precision_scope"]


def test_unique_date_in_another_clause_does_not_prove_literal_grounding():
    source = "A meeting is on 2027-08-19 and the deadline is tomorrow."
    fact = SimpleNamespace(
        object=SimpleNamespace(value=SimpleNamespace(canonical_value="2027-08-19")),
        assertion=_evidence(source, source[:-1]),
    )
    assert runner._literal_source_span(fact) == (None, "literal_source_span_unbound")


@pytest.mark.parametrize(("polarity", "commitment", "attributed"), [
    ("negative", "asserted", None),
    ("positive", "quoted", None),
    ("positive", "hypothetical", None),
    ("positive", "asserted", "person"),
])
def test_nonaffirmative_or_attributed_fact_does_not_match_affirmative_gold(polarity, commitment, attributed):
    source = "Ada joined Team Arbor."
    person = _mention(source, "Ada", "Person", "person")
    team = _mention(source, "Team Arbor", "Team", "team")
    fact = BootstrapProposalFactV3.model_construct(
        predicate_id="member_of", subject_mention_digest="person",
        object=BootstrapProposalEntityObjectV3.model_construct(kind="entity", mention_digest="team"),
        assertion=_evidence(source, source[:-1]), temporal_qualifiers=(),
        polarity=polarity, commitment=commitment, attributed_to_mention_digest=attributed,
    )
    payload = SimpleNamespace(normalized_proposals=(SimpleNamespace(mentions=(person, team), operation_members=(fact,)),))
    edge, = runner._proposal_edges(payload, unscored_literals=[])
    gold = runner.Edge(predicate="member_of", subject=runner._mention_span(person),
                       object=runner._mention_span(team), citation=runner._evidence_span(fact.assertion))
    assert edge.direction() != gold.direction()
    assert edge != gold
    assert runner._diagnostic_matches({edge}, frozenset({gold})) == (0, 0)


def test_action_roles_temporal_anchors_and_states_use_typed_proposal_evidence():
    source = "Mina will handle the vendor call tomorrow."
    actor = _mention(source, "Mina", "Person", "actor")
    participant = BootstrapProposalActionRoleParticipantV3.model_construct(mention_digest="actor")
    binding = BootstrapProposalActionRoleBindingV3.model_construct(
        role_id="actor", endpoint_kind="actor", participants=(participant,),
    )
    action = BootstrapProposalActionStateV3.model_construct(
        action_anchor=_evidence(source, "vendor call"), assertion=_evidence(source, source[:-1]),
        role_bindings=(binding,), state_id="planned", temporal_qualifiers=(_evidence(source, "tomorrow"),),
    )
    payload = SimpleNamespace(normalized_proposals=(SimpleNamespace(mentions=(actor,), operation_members=(action,)),))

    unscored = []
    edges = runner._proposal_edges(payload, unscored_literals=[], unscored_operations=unscored)
    assert {(edge.predicate, edge.subject.text, edge.object.text) for edge in edges} == {
        ("actor", "vendor call", "Mina"), ("temporal_qualifier", "vendor call", "tomorrow"),
    }
    assert {edge.citation.text for edge in edges} == {source[:-1]}
    assert unscored == [{"kind": "action_state", "reason": "assertion_scope_and_role_citation_unverified"}]
    row = {"language": "en", "origin": "luna", "provider_attempts": 1,
           "expected_edges": 2, "proposed_edges": [edge.model_dump(mode="json") for edge in edges],
           "expected_entities": 0, "proposed_entities": [], "matched_entities": 0,
           "matched_directed_edges": 0, "matched_exact_citations": 0, "new_committed_claims": 0,
           "unscored_operations": unscored}
    summary = runner._summary([row])["all"]
    assert summary["directed_precision"] is None and summary["directed_recall_is_lower_bound"]
    assert {(kind, span.text) for kind, span in runner._proposal_entities(payload)} == {
        ("person", "Mina"), ("event", "vendor call"), ("time_expression", "tomorrow"),
    }
    assert {(span.text, state) for span, state in runner._proposal_event_states(payload)} == {("vendor call", "planned")}

    unknown = action.model_copy(update={"state_id": "started"})
    unknown_payload = SimpleNamespace(normalized_proposals=(SimpleNamespace(
        mentions=(actor,), operation_members=(unknown,),
    ),))
    assert {edge.predicate for edge in runner._proposal_edges(unknown_payload, unscored_literals=[])} == {
        "actor", "temporal_qualifier",
    }


def test_summary_counts_event_states_and_additional_languages():
    row = {
        "id": "case", "language": "fr", "origin": "stanza", "provider_attempts": 0,
        "expected_edges": 0, "proposed_edges": [], "expected_entities": 0,
        "proposed_entities": [], "matched_entities": 0, "matched_directed_edges": 0,
        "matched_exact_citations": 0, "new_committed_claims": 0,
        "expected_event_states": 2, "proposed_event_states": [{"state": "planned"}],
        "matched_event_states": 1,
    }
    summary = runner._summary([row])
    assert set(summary["by_language"]) == {"fr"}
    assert summary["all"]["event_state_precision"] == 1
    assert summary["all"]["event_state_recall"] == 0.5


def test_syntax_span_scores_are_separate_and_deduplicate_evidence():
    row = {"id": "case", "language": "es", "origin": "stanza", "provider_attempts": 0,
        "expected_edges": 0, "proposed_edges": [], "expected_entities": 2,
        "proposed_entities": [], "matched_entities": 0, "matched_directed_edges": 0,
        "matched_exact_citations": 0, "new_committed_claims": 0,
        "entity_type_evidence": "unverified_proposal_suggestions", "expected_source_syntax_spans": 2,
        "matched_source_syntax_spans": 1,
        "validated_source_syntax": [
            {"quote": "reunión", "start": 0, "end": 7, "evidence_kind": "shared_token"},
            {"quote": "reunión", "start": 0, "end": 7, "evidence_kind": "stanza_subtree_spacy_noun_phrase"},
            {"quote": "otro", "start": 8, "end": 12, "evidence_kind": "shared_token"},
        ]}
    result = runner._summary([row])["all"]
    assert result["source_syntax_span_precision"] == 0.5
    assert result["source_syntax_span_recall"] == 0.5
    assert result["source_syntax_semantic_status"] == "unverified"
    assert result["entity_type_metrics_scope"] == "unverified_proposal_suggestions"


def test_syntax_profile_requires_explicit_pack_data(tmp_path, monkeypatch):
    from memorii.integrations import hermes_local_authority

    path = tmp_path / "syntax.json"
    path.write_text(json.dumps({"language_packs": [{"language": "es", "stanza_phrase_head_upos": ["NOUN"],
        "spacy_phrase_head_upos": ["NOUN"], "stanza_subtree_relations": ["det"], "shared_token_upos": ["VERB"]}]}))
    monkeypatch.setattr(hermes_local_authority, "select_local_source_syntax_capability", lambda **kwargs: kwargs)
    selected = runner._stage_source_syntax_profile(config_path=path, home=tmp_path)
    pack, = selected["language_packs"]
    assert pack.language == "es" and pack.shared_token_upos == ("VERB",)
    path.write_text(json.dumps({"language_packs": [{"language": "es", "shared_token_upos": ["VERB"]}]}))
    with pytest.raises(ValueError, match="syntax inventories"):
        runner._stage_source_syntax_profile(config_path=path, home=tmp_path)


@pytest.mark.parametrize("level", ["class", "e2e"])
def test_shell_selects_syntax_only_with_source_mentions(tmp_path, level):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    docker = fake_bin / "docker"
    docker.write_text('#!/bin/sh\nif [ "$1" = image ]; then exit 0; fi\nprintf "%s\\n" "$@" > "$DOCKER_ARGUMENT_LOG"\n')
    docker.chmod(0o755)
    args_path = tmp_path / "docker-args"
    env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}", DOCKER_ARGUMENT_LOG=str(args_path),
        MEMORII_OPEN_GRAPH_CONFIG="/controlled/config", MEMORII_OPEN_GRAPH_ASSETS="/controlled/assets",
        MEMORII_SPACY_PYTHON="/controlled/spacy", MEMORII_FASTTEXT_PYTHON="/controlled/fasttext",
        MEMORII_NUMPY1_PYTHON="/controlled/numpy", MEMORII_SOURCE_SYNTAX_CONFIG="/controlled/syntax.json")
    env.pop("MEMORII_SOURCE_MENTIONS", None)
    wrapper = Path(__file__).with_name("run_extraction_evals.sh")
    result = subprocess.run([str(wrapper), level, "fallback", str(tmp_path / "results")], env=env,
                            capture_output=True, text=True)
    assert result.returncode == 2 and "MEMORII_SOURCE_MENTIONS=1" in result.stderr
    env["MEMORII_SOURCE_MENTIONS"] = "1"
    subprocess.run([str(wrapper), level, "fallback", str(tmp_path / "results")], env=env, check=True)
    args = args_path.read_text()
    assert "source=/controlled/syntax.json,target=/source-syntax-config.json,readonly" in args
    assert "MEMORII_SOURCE_SYNTAX_ENABLED=1" in args and "MEMORII_SOURCE_MENTIONS=1" in args


@pytest.mark.parametrize("level", ["class", "e2e"])
def test_shell_forwards_explicit_source_literal_date_selection(tmp_path, level):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    docker = fake_bin / "docker"
    docker.write_text('#!/bin/sh\nif [ "$1" = image ]; then exit 0; fi\nprintf "%s\\n" "$@" > "$DOCKER_ARGUMENT_LOG"\n')
    docker.chmod(0o755)
    args_path = tmp_path / "docker-args"
    env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}", DOCKER_ARGUMENT_LOG=str(args_path),
        MEMORII_OPEN_GRAPH_CONFIG="/controlled/config", MEMORII_OPEN_GRAPH_ASSETS="/controlled/assets",
        MEMORII_SPACY_PYTHON="/controlled/spacy", MEMORII_FASTTEXT_PYTHON="/controlled/fasttext",
        MEMORII_NUMPY1_PYTHON="/controlled/numpy", MEMORII_SOURCE_LITERAL_DATES="1",
        MEMORII_SOURCE_LITERAL_DATE_CONFIG="/controlled/date-pack.json")
    env.pop("MEMORII_SOURCE_SYNTAX_CONFIG", None)
    wrapper = Path(__file__).with_name("run_extraction_evals.sh")
    subprocess.run([str(wrapper), level, "fallback", str(tmp_path / "results")], env=env, check=True)
    assert "MEMORII_SOURCE_LITERAL_DATES=1" in args_path.read_text()
    assert "source=/controlled/date-pack.json,target=/source-date-config.json,readonly" in args_path.read_text()


@pytest.mark.parametrize("literal_type", ("date", "local_date"))
def test_unbound_dates_make_exact_entity_precision_unavailable(literal_type):
    row = {
        "language": "en", "origin": "stanza", "provider_attempts": 0, "expected_edges": 1,
        "proposed_edges": [], "unscored_literal_edges": [{"literal_type": literal_type}],
        "expected_entities": 2, "proposed_entities": [{"type": "project"}], "matched_entities": 1,
        "matched_directed_edges": 0, "matched_exact_citations": 0, "new_committed_claims": 0,
    }
    scores = runner._summary([row])["all"]
    assert scores["entity_count_uncertain"] is True
    assert scores["entity_precision"] is None and scores["entity_precision_conservative"] == 0.5


def test_proposal_type_and_edge_metrics_are_not_labeled_as_committed_readback():
    row = {
        "language": "en", "origin": "stanza", "provider_attempts": 0, "expected_edges": 1,
        "proposed_edges": [{}], "expected_entities": 2, "proposed_entities": [{}, {}], "matched_entities": 2,
        "entity_type_evidence": "unverified_proposal_suggestions", "matched_directed_edges": 1,
        "matched_exact_citations": 1, "matched_typed_edges": 1, "matched_typed_citations": 1,
        "new_committed_claims": 0,
    }
    scores = runner._summary([row])["all"]
    assert scores["edge_metrics_scope"] == "normalized_proposals_not_committed_readback"
    assert scores["typed_edge_metrics_scope"] == "proposal_edges_and_proposal_type_suggestions"
    assert scores["typed_edge_type_evidence"] == "unverified_proposal_suggestions"
    assert scores["typed_edges_matched"] == 1 and scores["committed_claims"] == 0


def test_diagnostic_matching_preserves_exact_scores_and_prevents_duplicate_matches():
    def span(text, start):
        return runner.SourceGraphSpan(text=text, start=start, end=start + len(text))

    expected = runner.Edge(
        predicate="owner", subject=span("Atlas", 4), object=span("Ada", 25), citation=span("Atlas project owner", 4),
    )
    broader = runner.Edge(
        predicate="owner", subject=span("The Atlas project", 0), object=span("Ada", 25),
        citation=span("Atlas project owner.", 4),
    )
    wrong_direction = runner.Edge(
        predicate="owner", subject=span("Ada", 25), object=span("Atlas", 4), citation=span("Atlas project owner", 4),
    )
    assert broader not in {expected}
    assert runner._diagnostic_matches({broader}, frozenset({expected})) == (1, 0)
    assert runner._diagnostic_matches({wrong_direction}, frozenset({expected})) == (0, 1)
    assert runner._diagnostic_matches({broader, wrong_direction}, frozenset({expected})) == (1, 1)


def test_type_aware_edge_rejects_a_service_mistyped_as_project():
    note = next(
        runner.LabeledNote.model_validate_json(line) for line in runner.LABELS.read_bytes().splitlines()
        if json.loads(line)["id"] == "same-name-project-and-service-en"
    )
    expected = next(edge for edge in runner.gold_edges(note) if edge.predicate == "operator")
    wrong_types = {("project", expected.subject), ("team", expected.object)}
    assert expected in runner.gold_edges(note)
    assert runner._typed_matches({expected}, wrong_types, note) == (0, 0)
    assert runner._typed_matches({expected}, {("service", expected.subject), ("team", expected.object)}, note) == (1, 1)


def test_live_runner_uses_production_transport_and_scores_the_committed_fact(tmp_path, monkeypatch):
    asset_path = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if asset_path is None:
        pytest.skip("requires pinned Stanza assets")
    calls = []
    source = "The owner of the Saffron Quay project is Tessa Park"

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(status="completed", model=kwargs["model"], output=[], output_text=json.dumps({
            "abstained": False, "candidates": [{
                "predicate_id": "project_owner", "assertion_quote": source, "subject_quote": "Saffron Quay",
                "predicate_anchor_quote": "owner", "value_quote": "Tessa Park",
            }],
        }))

    def client(**kwargs):
        assert kwargs["max_retries"] == 0
        assert kwargs["base_url"] == "https://api.openai.com/v1"
        return SimpleNamespace(responses=SimpleNamespace(create=create))

    fake_sdk = ModuleType("openai")
    fake_sdk.OpenAI = client
    fake_sdk.OpenAIError = LunaResponsesSdkError
    monkeypatch.setitem(sys.modules, "openai", fake_sdk)
    output = tmp_path / "live.json"
    report = runner.evaluate(
        mode="live", assets=Path(asset_path), output=output, limit=1, key="controlled-test", model="gpt-5.4-nano",
    )
    assert len(calls) == 1
    assert calls[0]["model"] == report["model"] == "gpt-5.4-nano"
    assert report["live_provider_calls"] == 1 and report["scripted_provider_calls"] == 0
    assert report["cases"][0]["origin"] == "luna"
    assert report["cases"][0]["matched_entities"] == 2
    assert report["cases"][0]["matched_exact_citations"] == 1
    assert report["cases"][0]["new_committed_claims"] == 1
    assert report["cases"][0]["unscored_literal_edges"] == []
    assert report["summary"]["all"]["unscored_literal_edges"] == 0


def test_runner_records_production_failure_without_hiding_it(tmp_path, monkeypatch):
    asset_path = os.environ.get("MEMORII_TEST_STANZA_ASSETS")
    if asset_path is None:
        pytest.skip("requires pinned Stanza assets")
    from memorii.core.semantic_ingestion.hermes_completed_turn_runtime import (
        HermesCompletedTurnRuntime,
    )

    def fail(_runtime, _work):
        raise RuntimeError("controlled production failure")

    monkeypatch.setattr(HermesCompletedTurnRuntime, "_process", fail)
    report = runner.evaluate(
        mode="fallback", assets=Path(asset_path), output=tmp_path / "fallback.json", limit=1, key=None,
    )
    case, = report["cases"]
    assert case["origin"] == "unavailable"
    assert case["failure"] == "RuntimeError: controlled production failure"
    assert case["provider_attempts"] == 0
    assert report["summary"]["all"]["directed_recall"] == 0


@pytest.mark.parametrize(
    ("text", "predicate", "value_quote", "expected_value", "expected_reason"),
    [
        ("The Larkspur project deadline is 20270819.", "project_deadline", "20270819", "2027-08-19",
         "literal_absent_from_assertion"),
        ("Atlas status is active and active.", "project_status", "active ", "active",
         "ambiguous_literal_span"),
        ("Atlas status is aaa and ready.", "project_status", "aa ", "aa", "ambiguous_literal_span"),
        ("The Larkspur project deadline is 2027-08-19.", "project_deadline", "2027-08-19", "2027-08-19",
         "literal_source_span_unbound"),
    ],
)
def test_literal_scoring_counts_all_valid_production_predictions(
    text, predicate, value_quote, expected_value, expected_reason,
):
    from hashlib import sha256

    from memorii.core.semantic_ingestion.bootstrap_v3_proposal import (
        normalize_bootstrap_provider_proposal,
    )
    from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
        VerifiedBootstrapV3ResourcePolicy,
    )
    from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import (
        CurrentBootstrapV3QuoteAuthority,
    )
    from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import (
        CurrentBootstrapV3RequestMaterializer,
    )
    from memorii.core.semantic_ingestion.project_assertions import (
        ProjectAssertionProviderProposalAdapter,
    )
    from memorii.core.semantic_ingestion.project_assertions_profile import (
        load_project_assertions_bundle,
    )

    # Import the repository's admitted-source fixture after the installed
    # package has been loaded, so production modules stay wheel-backed.
    repository = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(repository / "memorii"))
    try:
        from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
            build_bootstrap_freeform_prepared_source,
        )

        prepared = build_bootstrap_freeform_prepared_source(
            source_id="literal-score", source_text=text, source_digest=sha256(text.encode()).hexdigest(),
        )
    finally:
        sys.path.pop(0)
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(load_project_assertions_bundle())
    material = CurrentBootstrapV3RequestMaterializer(resource_policy=policy).materialize(source=prepared)
    request, = material.runtime_authority.proposal_requests
    quotes = CurrentBootstrapV3QuoteAuthority()
    quotes.register(material)
    adapter = ProjectAssertionProviderProposalAdapter(
        semantic_contract_digest=policy.catalog_digest, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
    )
    response = {
        "abstained": False,
        "candidates": [{
            "predicate_id": predicate, "assertion_quote": text,
            "subject_quote": "Atlas" if predicate == "project_status" else "Larkspur",
            "predicate_anchor_quote": "status" if predicate == "project_status" else "deadline",
            "value_quote": value_quote,
        }],
    }
    proposal, error = adapter.assess_response(request=request, response_text=json.dumps(response))
    assert error is None and proposal is not None and len(proposal.facts) == 1
    assert proposal.facts[0].object.canonical_value == expected_value
    normalized = normalize_bootstrap_provider_proposal(
        provider=proposal, request=request, originating_attempt_digest="0" * 64,
        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
        payload_limit_authority=material.runtime_authority.payload_limit_authority,
    )
    missing: list[dict] = []
    edges = runner._proposal_edges(SimpleNamespace(normalized_proposals=(normalized,)), unscored_literals=missing)
    if expected_reason is None:
        assert len(edges) == 1 and not missing
    else:
        assert not edges and len(missing) == 1
        assert missing[0]["reason"] == expected_reason
        assert missing[0]["canonical_value"] == expected_value
        assert missing[0]["assertion"]["text"] == text
    row = {
        "id": "one", "language": "en", "origin": "luna", "provider_attempts": 1,
        "expected_edges": 1, "proposed_edges": [edge.model_dump(mode="json") for edge in edges],
        "unscored_literal_edges": missing, "expected_entities": 0, "proposed_entities": [],
        "matched_entities": 0, "matched_directed_edges": int(expected_reason is None),
        "matched_exact_citations": int(expected_reason is None), "new_committed_claims": 0,
    }
    scores = runner._summary([row])["all"]
    assert scores["proposed_edges"] == 1
    assert scores["unscored_literal_edges"] == int(expected_reason is not None)
    assert scores["directed_precision"] == int(expected_reason is None)
    assert scores["exact_citation_precision"] == int(expected_reason is None)

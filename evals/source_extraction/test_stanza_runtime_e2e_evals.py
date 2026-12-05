"""E2E evaluation mechanics without models or network access."""
from __future__ import annotations

import importlib.util
import json
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace


def test_fallback_uses_receipt_and_counts_controlled_sdk_calls(tmp_path, monkeypatch):
    root = Path(__file__).parent
    monkeypatch.syspath_prepend(str(root))
    spec = importlib.util.spec_from_file_location("stanza_e2e_eval_test", root / "stanza_runtime_e2e_evals.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from memorii.core.semantic_ingestion.stanza_only_luna_transport import (
        StanzaOnlyLunaTransport,
    )
    from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1

    source_ids = []
    class Runtime:
        def wait_for_idle(self, *, timeout):
            assert timeout > 0
        def sync_completed_turn(self, *, user_content, **_kwargs):
            request = StanzaOnlyRequestV1.for_source(source_id="source:test", source_digest="d" * 64,
                source_text=user_content, language="en", selection_digest="a" * 64)
            transport = StanzaOnlyLunaTransport(model="controlled", is_authorized=lambda _: True,
                                                 credential_resolver=lambda: "controlled")
            for _ in range(3):
                result = transport(request, source_text=user_content, permit=lambda: True)
                assert result.outcome == "retryable_failure" and result.dispatched
            return SimpleNamespace(source_id="source:test")
        def read_stanza_only_candidates(self, *, request, **_kwargs):
            source_ids.append(request.source_id)
            return SimpleNamespace(status="unavailable", candidate=None)
        def close(self, *, timeout):
            assert timeout > 0
    runtime = Runtime()
    binding = SimpleNamespace(completed_turn_runtime=runtime, absent_author_id="user:test")
    entry = SimpleNamespace(load=lambda: lambda _context, **_kwargs: binding)
    monkeypatch.setattr(module, "entry_points", lambda **_kwargs: (entry,))
    monkeypatch.setattr(module, "authorize_local_level2", lambda **_kwargs: None)
    monkeypatch.setattr(module, "select_configured_stanza_only_profile", lambda **_kwargs: None)
    output = tmp_path / "report.json"
    config = tmp_path / "config.json"
    config.write_text("{}")
    monkeypatch.setattr(sys, "argv", ["e2e", "--mode", "fallback", "--config", str(config),
        "--assets", str(tmp_path), "--corpus", str(root / "labels.jsonl"), "--output", str(output), "--limit", "1"])
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    module.main()
    report = json.loads(output.read_text())
    assert report["corpus_sha256"] == sha256((root / "labels.jsonl").read_bytes()).hexdigest()
    assert not report["complete"] and report["selected_cases_completed"]
    assert source_ids == ["source:test"]
    assert report["cases"][0]["candidate_read_status"] == "unavailable"
    assert report["cases"][0]["simulated_provider_attempts"] == 3
    assert report["cases"][0]["actual_provider_attempts"] == 0
    assert report["candidate_scores"]["all"]["notes"] == 1
    assert "not evaluated" in report["committed_graph_scores"]


def test_live_mode_uses_selected_model_and_scoped_attempt_bounds_without_network(tmp_path, monkeypatch):
    root = Path(__file__).parent
    monkeypatch.syspath_prepend(str(root))
    spec = importlib.util.spec_from_file_location("stanza_e2e_eval_live_test", root / "stanza_runtime_e2e_evals.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from memorii.core.semantic_ingestion.stanza_only_luna_transport import (
        StanzaOnlyLunaTransport,
    )
    from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1

    simulated_wire_calls = []
    class Endpoint:
        def create(self, **kwargs):
            simulated_wire_calls.append(kwargs["model"])
            return SimpleNamespace(status="failed")
    def sdk_factory(**_kwargs):
        return SimpleNamespace(responses=Endpoint())
    original_init = StanzaOnlyLunaTransport.__init__
    def init_with_controlled_sdk(self, *args, **kwargs):
        kwargs["sdk_factory"] = sdk_factory
        original_init(self, *args, **kwargs)
    monkeypatch.setattr(StanzaOnlyLunaTransport, "__init__", init_with_controlled_sdk)

    class Runtime:
        def wait_for_idle(self, *, timeout):
            assert timeout > 0
        def sync_completed_turn(self, *, user_content, **_kwargs):
            request = StanzaOnlyRequestV1.for_source(source_id="source:test", source_digest="d" * 64,
                source_text=user_content, language="en", selection_digest="a" * 64)
            transport = StanzaOnlyLunaTransport(model="chosen-model", is_authorized=lambda _: True,
                                                 credential_resolver=lambda: "controlled")
            for _ in range(3):
                assert transport(request, source_text=user_content, permit=lambda: True).dispatched
            return SimpleNamespace(source_id="source:test")
        def read_stanza_only_candidates(self, *, request, **_kwargs):
            assert request.source_id == "source:test"
            return SimpleNamespace(status="source_only", candidate=None,
                                   provider_attempts_lower_bound=3, provider_attempts_upper_bound=3)
        def close(self, *, timeout):
            assert timeout > 0
    binding = SimpleNamespace(completed_turn_runtime=Runtime(), absent_author_id="user:test")
    entry = SimpleNamespace(load=lambda: lambda _context, **_kwargs: binding)
    selected = []
    monkeypatch.setattr(module, "entry_points", lambda **_kwargs: (entry,))
    monkeypatch.setattr(module, "authorize_local_level2", lambda **_kwargs: None)
    monkeypatch.setattr(module, "select_configured_stanza_only_profile", lambda **kwargs: selected.append(kwargs))
    output = tmp_path / "live.json"
    config = tmp_path / "config.json"
    config.write_text("{}")
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-test-only")
    monkeypatch.setenv("MEMORII_EXTRACTION_MODEL", "chosen-model")
    monkeypatch.setenv("MEMORII_EXTRACTION_MODEL_RELEASE_SHA256", "a" * 64)
    monkeypatch.setattr(sys, "argv", ["e2e", "--mode", "live", "--config", str(config), "--assets", str(tmp_path),
        "--corpus", str(root / "labels.jsonl"), "--output", str(output), "--limit", "1"])
    module.main()
    report = json.loads(output.read_text())
    assert report["mode"] == "live" and report["model"] == "chosen-model"
    assert selected[0]["model"] == "chosen-model" and selected[0]["model_release_sha256"] == "a" * 64
    assert simulated_wire_calls == ["chosen-model"] * 3
    assert report["cases"][0]["simulated_provider_attempts"] == 0
    assert report["cases"][0]["actual_provider_attempts_lower_bound"] == 3
    assert report["cases"][0]["actual_provider_attempts_upper_bound"] == 3
    assert "controlled-test-only" not in output.read_text()


def test_live_attempt_counts_preserve_unknown_and_indeterminate_bounds(monkeypatch):
    root = Path(__file__).parent
    monkeypatch.syspath_prepend(str(root))
    spec = importlib.util.spec_from_file_location("stanza_e2e_eval_bounds_test", root / "stanza_runtime_e2e_evals.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from memorii.core.semantic_ingestion.stanza_only_read import StanzaOnlyReadResult

    unavailable = StanzaOnlyReadResult(status="unavailable")
    unknown_completion = StanzaOnlyReadResult(status="indeterminate", provider_attempts_lower_bound=1,
                                               provider_attempts_upper_bound=2)
    assert module._actual_attempt_bounds(mode="live", read=unavailable) == (None, None)
    assert module._actual_attempt_bounds(mode="live", read=unknown_completion) == (1, 2)
    assert module._actual_attempt_bounds(mode="fallback", read=unavailable) == (0, 0)

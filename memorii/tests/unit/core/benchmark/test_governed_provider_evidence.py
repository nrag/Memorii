from __future__ import annotations

import pytest
from memorii.core.benchmark.governed_provider_evidence import (
    CheckpointReadAnchor,
    ExtractionTerminalAnchor,
    GovernedProviderEvidence,
    GovernedRuntimeReceipts,
    PendingExtractionAnchor,
)
from memorii.core.benchmark.reproducibility import canonical_json_digest

_EXTRACTION_MODEL = "gpt-6-luna"
_QUERY_MODEL = "gpt-4.1-mini"


def _seal_dispatch_inventory(raw: dict) -> dict:
    for lane, collection, coordinate in (
        ("extraction", "extraction_terminals", "operation_fence_digest"),
        ("extraction", "pending_extractions", "operation_fence_digest"),
        ("query", "query_invocations", "invocation_id"),
    ):
        for outcome in raw.get(collection, []):
            outcome["dispatch_digest"] = canonical_json_digest([
                (row["request_digest"], row["requested_model"], row["actual_model"], row["status"], row.get("validation_failure"), row["outcome"])
                for row in raw["dispatches"] if row["lane"] == lane and row[coordinate] == outcome[coordinate]
            ])
    return raw


def _evidence() -> dict:
    source = {
        "scenario_index": 0,
        "operation_fence_digest": "a" * 64,
        "source_id": "source-id",
        "source_digest": "b" * 64,
        "preparation_fingerprint": "c" * 64,
    }
    extraction = source | {
        "lane": "extraction", "request_digest": "d" * 64, "requested_model": _EXTRACTION_MODEL,
    }
    query = {
        "scenario_index": 0, "lane": "query", "invocation_id": "first-read", "ordinal": 1,
        "request_digest": "e" * 64, "requested_model": _QUERY_MODEL, "actual_model": _QUERY_MODEL,
        "status": "succeeded", "outcome": "response_received",
    }
    return _seal_dispatch_inventory({
        "dispatches": [
            extraction | {"ordinal": 1, "status": "provider_error", "actual_model": None, "outcome": "sdk_error"},
            extraction | {"ordinal": 2, "status": "succeeded", "actual_model": _EXTRACTION_MODEL, "outcome": "response_received"},
            query,
            query | {"invocation_id": "second-read", "actual_model": f"{_QUERY_MODEL}-2025-04-14"},
        ],
        "extraction_terminals": [source | {
            "terminal_digest": "f" * 64, "writer_commit_binding_digest": "0" * 64, "request_digests": ["d" * 64],
            "disposition": "fully_committed", "extraction_status": "succeeded",
        }],
        "query_invocations": [
            {"scenario_index": 0, "checkpoint_index": 0, "invocation_id": "first-read", "request_digests": ["e" * 64]},
            {"scenario_index": 0, "checkpoint_index": 1, "invocation_id": "second-read", "request_digests": ["e" * 64]},
        ],
    })


def _receipts(original: dict | None = None) -> GovernedRuntimeReceipts:
    if original is None:
        original = _evidence()
    return GovernedRuntimeReceipts(
        extraction_terminals=(ExtractionTerminalAnchor(
            scenario_index=0, operation_fence_digest="a" * 64, terminal_digest="f" * 64, source_id="source-id",
            source_digest="b" * 64, preparation_fingerprint="c" * 64, disposition="fully_committed",
            writer_commit_binding_digest="0" * 64,
            dispatch_digest=original["extraction_terminals"][0]["dispatch_digest"],
        ),),
        checkpoint_reads=(
            CheckpointReadAnchor(scenario_index=0, checkpoint_index=0, scenario_id="scenario", checkpoint_id="one", disposition="invoked", invocation_id="first-read", dispatch_digest=original["query_invocations"][0]["dispatch_digest"]),
            CheckpointReadAnchor(scenario_index=0, checkpoint_index=1, scenario_id="scenario", checkpoint_id="two", disposition="invoked", invocation_id="second-read", dispatch_digest=original["query_invocations"][1]["dispatch_digest"]),
            CheckpointReadAnchor(scenario_index=0, checkpoint_index=2, scenario_id="scenario", checkpoint_id="three", disposition="ingestion_blocked", invocation_id=None),
        ),
    )


def test_dispatch_health_counts_retry_and_repeated_query_separately_from_terminal() -> None:
    evidence = GovernedProviderEvidence.model_validate(_evidence())
    observed = _receipts()
    observed.verify_checkpoint_order(("scenario",), (("scenario", "one"), ("scenario", "two"), ("scenario", "three")))
    evidence.verify_runtime_receipts(observed)
    health = evidence.runtime_health(
        mode="hybrid", execution_source="mixed", metadata={"model": _QUERY_MODEL}, extraction_model=_EXTRACTION_MODEL,
    )
    assert health.operation_outcome_count == health.committed_operations == 1
    assert health.attempted_calls == 4 and health.extraction_attempted_calls == health.structured_query_attempted_calls == 2
    assert health.provider_failures == 1 and health.provider_successes == 3
    assert health.model_identity_mismatches == 0 and health.fallbacks == 0
    assert not health.clean_runtime_gate
    assert GovernedProviderEvidence.model_validate_json(evidence.model_dump_json()) == evidence


@pytest.mark.parametrize(
    ("collection", "index", "field", "value", "message"),
    [
        ("dispatches", 0, "operation_fence_digest", "1" * 64, "does not join its authorized source terminal"),
        ("dispatches", 0, "source_digest", "1" * 64, "does not join its authorized source terminal"),
        ("dispatches", 0, "ordinal", 2, "do not cover the joined request sequence"),
        ("dispatches", 0, "status", "not_attempted", "requires an SDK call"),
        ("dispatches", 1, "outcome", "sdk_error", "an SDK error requires a provider error without a response model"),
        ("dispatches", 3, "invocation_id", "unissued-read", "does not join an authorized invocation"),
        ("query_invocations", 1, "checkpoint_index", 0, "repeats an invocation or checkpoint"),
        ("extraction_terminals", 0, "request_digests", [], "do not cover the joined request sequence"),
    ],
)
def test_dispatch_evidence_rejects_substituted_or_duplicate_joins(collection, index, field, value, message) -> None:
    raw = _evidence()
    raw[collection][index][field] = value
    with pytest.raises(ValueError, match=message):
        GovernedProviderEvidence.model_validate(raw)


@pytest.mark.parametrize("actual_model", ["different-model", f"{_EXTRACTION_MODEL}-2026-12-01", None])
def test_dispatch_evidence_requires_an_exact_extraction_model_on_responses(actual_model: str | None) -> None:
    raw = _evidence()
    raw["dispatches"][1]["actual_model"] = actual_model
    if actual_model is None:
        raw["dispatches"][1].update(status="schema_error", validation_failure="output_validation")
    evidence = GovernedProviderEvidence.model_validate(_seal_dispatch_inventory(raw))
    health = evidence.runtime_health(
        mode="hybrid", execution_source="mixed", metadata={"model": _QUERY_MODEL}, extraction_model=_EXTRACTION_MODEL,
    )
    assert health.model_identity_mismatches == 1 and not health.clean_runtime_gate
    assert health.extraction_attempted_calls == 2


def test_receipts_deny_missing_checkpoint() -> None:
    with pytest.raises(ValueError, match="do not cover the ordered benchmark checkpoints"):
        _receipts().verify_checkpoint_order(("scenario",), (("scenario", "one"), ("scenario", "two")))


@pytest.mark.parametrize("lane", ["extraction", "query"])
def test_response_cannot_claim_missing_model_as_sdk_error_when_rewriting_inventory(lane: str) -> None:
    raw = _evidence()
    dispatch = next(row for row in raw["dispatches"] if row["lane"] == lane)
    dispatch.update(outcome="response_received", status="provider_error", actual_model=None)
    evidence = GovernedProviderEvidence.model_validate(_seal_dispatch_inventory(raw))
    observed = _receipts(raw)
    evidence.verify_runtime_receipts(observed)
    health = evidence.runtime_health(
        mode="hybrid", execution_source="mixed", metadata={"model": _QUERY_MODEL}, extraction_model=_EXTRACTION_MODEL,
    )
    assert health.model_identity_mismatches == 1 and health.attempted_calls == 4

    dispatch["outcome"] = "sdk_error"
    rehashed = GovernedProviderEvidence.model_validate(_seal_dispatch_inventory(raw))
    with pytest.raises(ValueError, match="does not match the independently observed"):
        rehashed.verify_runtime_receipts(observed)


@pytest.mark.parametrize("failure", ["source-substituted", "source-omitted", "writer-substituted", "invocation-substituted"])
def test_evidence_cannot_replace_or_omit_independent_runtime_receipts(failure: str) -> None:
    raw = _evidence()
    if failure == "source-substituted":
        raw["dispatches"][0]["source_id"] = "never-admitted"
        raw["dispatches"][1]["source_id"] = "never-admitted"
        raw["extraction_terminals"][0]["source_id"] = "never-admitted"
    elif failure == "source-omitted":
        del raw["dispatches"][:2]
        raw["extraction_terminals"].clear()
    elif failure == "writer-substituted":
        raw["extraction_terminals"][0]["writer_commit_binding_digest"] = "1" * 64
    else:
        raw["dispatches"][2]["invocation_id"] = "never-issued"
        raw["query_invocations"][0]["invocation_id"] = "never-issued"
    evidence = GovernedProviderEvidence.model_validate(raw)
    with pytest.raises(ValueError, match="does not match the independently observed"):
        evidence.verify_runtime_receipts(_receipts())


def test_joint_model_substitution_and_partial_commit_remain_failures() -> None:
    raw = _evidence()
    raw["dispatches"][1].update(requested_model="unselected-model", actual_model="unselected-model")
    raw["dispatches"][2].update(requested_model="unselected-model", actual_model="unselected-model")
    raw["extraction_terminals"][0]["disposition"] = "partially_committed"
    health = GovernedProviderEvidence.model_validate(_seal_dispatch_inventory(raw)).runtime_health(
        mode="hybrid", execution_source="mixed", extraction_model=_EXTRACTION_MODEL,
        metadata={"model": _QUERY_MODEL, "extraction_model": "unselected-model"},
    )
    assert health.model_identity_mismatches == 2 and health.partial_extractions == 1
    assert {"runtime_provider_model_mismatch", "runtime_partial_extraction"}.issubset(health.failure_buckets)


def test_deleted_retry_cannot_match_original_dispatch_inventory() -> None:
    raw = _evidence()
    del raw["dispatches"][0]
    raw["dispatches"][0]["ordinal"] = 1
    with pytest.raises(ValueError, match="do not match the recorded inventory"):
        GovernedProviderEvidence.model_validate(raw)
    rehashed = GovernedProviderEvidence.model_validate(_seal_dispatch_inventory(raw))
    with pytest.raises(ValueError, match="independently observed extraction terminals"):
        rehashed.verify_runtime_receipts(_receipts())


def test_pending_source_preserves_physical_dispatches_without_claiming_a_terminal() -> None:
    raw = _evidence()
    outcome = raw["extraction_terminals"].pop()
    pending = {key: value for key, value in outcome.items() if key not in {
        "terminal_digest", "writer_commit_binding_digest", "disposition", "extraction_status",
    }}
    pending["operation_control_digest"] = "9" * 64
    raw["pending_extractions"] = [pending]
    evidence = GovernedProviderEvidence.model_validate(raw)
    observed = GovernedRuntimeReceipts(
        extraction_terminals=(), checkpoint_reads=_receipts().checkpoint_reads,
        pending_extractions=(PendingExtractionAnchor.model_validate({
            key: value for key, value in pending.items() if key != "request_digests"
        }),),
    )
    evidence.verify_runtime_receipts(observed)
    health = evidence.runtime_health(
        mode="hybrid", execution_source="mixed", metadata={"model": _QUERY_MODEL}, extraction_model=_EXTRACTION_MODEL,
    )
    assert health.attempted_calls == 4 and health.extraction_attempted_calls == 2
    assert health.operation_outcome_count == health.committed_operations == 0
    assert health.missing_operation_outcomes == 1
    assert "runtime_missing_evolution_outcome" in health.failure_buckets

"""Runner contract checks for the oracle-isolated runtime session."""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from memorii.core.benchmark.memory_evolution_runtime import runner
from memorii.core.benchmark.memory_evolution_runtime.extractors import RecordedExtractionRun
from memorii.core.benchmark.memory_evolution_runtime.runtime_session import (
    RuntimeCheckpointRead,
    RuntimeCheckpointReadRequest,
    RuntimeIntakeReceipt,
    RuntimeObservation,
    runtime_observation,
)
from memorii.core.benchmark.memory_evolution_sim import generate_memory_evolution_sim_scenarios
from memorii.core.benchmark.memory_evolution_sim.directory_fixtures import DirectoryFixtureInputs
from memorii.core.memory_evolution import MemoryGraphSnapshot
from memorii.core.prompts.registry import default_prompt_root


class _Session:
    def __init__(self) -> None:
        self.positions: list[int] = []
        self.observations: list[RuntimeObservation] = []
        self.requests: list[RuntimeCheckpointReadRequest] = []

    def ingest(self, position: int, observation: RuntimeObservation) -> RuntimeIntakeReceipt:
        self.positions.append(position)
        self.observations.append(observation)
        return RuntimeIntakeReceipt(source_ids=(f"canonical-source:{len(self.observations)}",))

    def read_checkpoint(self, request: RuntimeCheckpointReadRequest) -> RuntimeCheckpointRead:
        self.requests.append(request)
        return RuntimeCheckpointRead(retrieval_decision=None, composition_failures=("test_read_unavailable",))

    def graph_snapshot(self) -> MemoryGraphSnapshot:
        return MemoryGraphSnapshot(snapshot_id="native-runtime")

    def work_state(self) -> None:
        return None

    def extraction_runs(self) -> Sequence[RecordedExtractionRun]:
        return ()


def _scenario():
    return generate_memory_evolution_sim_scenarios(profile="adversarial", scenario_count=1, seed=7, noise_rate=0.35)[0]


def _unexpected(*_args: object, **_kwargs: object):
    raise AssertionError("legacy or live composition was initialized")


def test_native_session_isolated_from_oracle_identities_and_legacy_factory(monkeypatch) -> None:
    monkeypatch.setattr(runner, "build_legacy_runtime_session", _unexpected)
    scenario = _scenario()
    first, second, *remaining = scenario.observations
    first = first.model_copy(update={"timestamp": min(first.timestamp, second.timestamp), "event_id": "first"})
    second = second.model_copy(update={"timestamp": first.timestamp, "event_id": "second"})
    original = scenario.model_copy(update={"observations": [first, second, *remaining]})
    altered = original.model_copy(update={"observations": [
        first.model_copy(update={
            "event_id": "z-private-event", "transition_id": "private-transition", "exposed_entity_ids": ["private-entity"],
            "exposed_claim_ids": ["private-claim"], "exposed_relation_ids": ["private-relation"],
            "hidden_distractor_ids": ["private-distractor"], "trust_level": (first.trust_level + 1) % 6,
        }),
        second.model_copy(update={"event_id": "a-private-event"}),
        *remaining,
    ]})
    sessions: list[_Session] = []

    def session_factory() -> _Session:
        session = _Session()
        sessions.append(session)
        return session

    rows = runner.run_runtime_scenarios(
        scenarios=[original, altered], mode="rule", dry_run=True, allow_live=False,
        prompt_root=default_prompt_root(), live_client_factory=_unexpected, session_factory=session_factory,
    )
    assert len(rows.scenario_rows) == len(sessions) == 2
    assert sessions[0].observations == sessions[1].observations
    assert sessions[0].positions == sessions[1].positions
    assert sessions[0].positions[:2] == [0, 1]
    assert [observation.text for observation in sessions[0].observations[:2]] == [first.text, second.text]
    assert not any(hasattr(sessions[1].observations[0], field) for field in (
        "event_id", "transition_id", "exposed_entity_ids", "exposed_claim_ids", "exposed_relation_ids",
        "hidden_distractor_ids", "trust_level",
    ))


def test_native_read_only_receives_public_checkpoint_arguments(monkeypatch) -> None:
    monkeypatch.setattr(runner, "runtime_retrieval_invocation", _unexpected)
    scenario = _scenario()
    checkpoint = scenario.checkpoints[0].model_copy(update={
        "request_task_id": "host-task", "request_session_id": "host-session", "request_user_id": "host-user",
    })
    altered = checkpoint.model_copy(update={
        "required_retrieval_view": "all_versions", "checkpoint_type": "execution_continuation",
    })
    session = _Session()
    runner.run_runtime_scenarios(
        scenarios=[scenario.model_copy(update={"observations": [], "checkpoints": [checkpoint, altered]})],
        mode="rule", dry_run=True, allow_live=False, prompt_root=default_prompt_root(), session_factory=lambda: session,
    )
    assert session.requests == [
        RuntimeCheckpointReadRequest(
            query_or_task=checkpoint.query_or_task, reference_time=checkpoint.timestamp, query_language=checkpoint.query_language,
            task_id="host-task", session_id="host-session", user_id="host-user", checkpoint_index=index,
        )
        for index in range(2)
    ]


def test_native_session_cannot_replace_an_earlier_source_position() -> None:
    class ReusedSourceSession(_Session):
        def ingest(self, position: int, observation: RuntimeObservation) -> RuntimeIntakeReceipt:
            super().ingest(position, observation)
            return RuntimeIntakeReceipt(source_ids=("reused-source",))

    with pytest.raises(ValueError, match="reused a canonical source across authored observations"):
        runner.run_runtime_scenarios(
            scenarios=[_scenario()], mode="rule", dry_run=True, allow_live=False,
            prompt_root=default_prompt_root(), live_client_factory=_unexpected, session_factory=ReusedSourceSession,
        )


def test_authored_delivery_matches_only_its_position_and_visible_bytes() -> None:
    fixtures: list[DirectoryFixtureInputs] = []
    scenario, = generate_memory_evolution_sim_scenarios(
        profile="adversarial", scenario_count=1, seed=7, noise_rate=0.35, on_directory_fixture=fixtures.append,
    )
    fixture, = fixtures
    directory = fixture.invocation().source
    position = directory.observation_index
    original = scenario.observations[position]
    visible = runtime_observation(original)
    assert fixture.source_at(position, visible) == directory
    assert fixture.source_at(len(scenario.observations), visible) is None
    with pytest.raises(ValueError, match="authored fixture position"):
        fixture.source_at(position, runtime_observation(original.model_copy(update={"text": "different report"})))


def test_runtime_rejects_ambiguous_composition_before_safety_or_transport(monkeypatch) -> None:
    monkeypatch.setattr(runner, "validate_runtime_live_safety", _unexpected)
    with pytest.raises(ValueError, match="exactly one provider or session factory"):
        runner.run_runtime_scenarios(
            scenarios=[_scenario()], mode="llm", dry_run=False, allow_live=True, prompt_root=default_prompt_root(),
            provider_factory=_unexpected, session_factory=_unexpected, live_client_factory=_unexpected,
        )

import pytest
from memorii.core.memory_plane.service import MemoryPlaneService
from memorii.core.retrieval import RetrievalPlanner
from memorii.core.retrieval.message_records import SearchLimits
from memorii.domain.enums import MemoryDomain
from memorii.domain.retrieval import RetrievalIntent, RetrievalScope


def test_prefetch_passes_full_scope_to_planning(monkeypatch) -> None:
    scopes = []
    original = RetrievalPlanner.build_plan

    def observe(self, **kwargs):
        scopes.append(kwargs["scope"])
        return original(self, **kwargs)

    monkeypatch.setattr(RetrievalPlanner, "build_plan", observe)
    MemoryPlaneService().prefetch_provider_context(
        "what was said?", session_id="session", task_id="task", user_id="user", top_k=5,
    )
    assert scopes == [RetrievalScope(session_id="session", task_id="task", user_id="user")]


def test_retrieval_planner_chooses_execution_memory_for_continue_execution() -> None:
    planner = RetrievalPlanner()
    plan = planner.build_plan(
        intent=RetrievalIntent.CONTINUE_EXECUTION,
        scope=RetrievalScope(task_id="task-1", execution_node_id="exec-1"),
    )

    domains = [query.domain for query in plan.queries]
    assert domains[0] == MemoryDomain.EXECUTION


def test_retrieval_planner_chooses_solver_episodic_semantic_for_debug() -> None:
    planner = RetrievalPlanner()
    plan = planner.build_plan(
        intent=RetrievalIntent.DEBUG_OR_INVESTIGATE,
        scope=RetrievalScope(task_id="task-1", execution_node_id="exec-1", solver_run_id="solver-1"),
    )

    domains = [query.domain for query in plan.queries]
    assert domains == [
        MemoryDomain.SOLVER,
        MemoryDomain.EPISODIC,
        MemoryDomain.SEMANTIC,
        MemoryDomain.EXECUTION,
        MemoryDomain.TRANSCRIPT,
    ]


def test_retrieval_planner_includes_namespace_and_scope_filters() -> None:
    planner = RetrievalPlanner()
    plan = planner.build_plan(
        intent=RetrievalIntent.RESUME_TASK,
        scope=RetrievalScope(task_id="task-1", execution_node_id="exec-1", solver_run_id="solver-1", agent_id="agent-1"),
    )

    query = plan.queries[0]
    assert query.scope.task_id == "task-1"
    assert query.namespace.execution_node_id == "exec-1"
    assert query.namespace.agent_id == "agent-1"


def test_retrieval_planner_can_request_raw_transcript_explicitly() -> None:
    planner = RetrievalPlanner()
    plan = planner.build_plan(
        intent=RetrievalIntent.ANSWER_WITH_USER_CONTEXT,
        scope=RetrievalScope(task_id="task-1", thread_id="thread-1"),
        include_raw_transcript=True,
    )

    transcript_query = next(query for query in plan.queries if query.domain == MemoryDomain.TRANSCRIPT)
    assert transcript_query.require_raw_transcript is True


def test_retrieval_planner_can_request_candidate_inclusion_explicitly() -> None:
    planner = RetrievalPlanner()
    plan = planner.build_plan(
        intent=RetrievalIntent.DEBUG_OR_INVESTIGATE,
        scope=RetrievalScope(task_id="task-1", execution_node_id="exec-1"),
        include_candidates=True,
    )
    assert plan.queries
    assert all(query.include_candidates is True for query in plan.queries)


def test_retrieval_planner_excludes_candidates_by_default() -> None:
    planner = RetrievalPlanner()
    plan = planner.build_plan(
        intent=RetrievalIntent.DEBUG_OR_INVESTIGATE,
        scope=RetrievalScope(task_id="task-1", execution_node_id="exec-1"),
    )
    assert plan.queries
    assert all(query.include_candidates is False for query in plan.queries)


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "intent", "scope", "namespace", "raw", "candidates"])
def test_message_plan_rejects_altered_transcript(mutation: str) -> None:
    class AlteredPlanner(RetrievalPlanner):
        def build_plan(self, **kwargs):
            plan = super().build_plan(**kwargs)
            transcript = next(q for q in plan.queries if q.domain == MemoryDomain.TRANSCRIPT)
            if mutation == "missing":
                plan.queries.remove(transcript)
            elif mutation == "duplicate":
                plan.queries.append(transcript)
            elif mutation == "intent":
                plan.intent = RetrievalIntent.RESUME_TASK
            else:
                changes = {
                    "scope": {"scope": RetrievalScope(task_id="other")},
                    "namespace": {"namespace": transcript.namespace.model_copy(update={"task_id": "other"})},
                    "raw": {"require_raw_transcript": False},
                    "candidates": {"include_candidates": True},
                }
                plan.queries[plan.queries.index(transcript)] = transcript.model_copy(update=changes[mutation])
            return plan

    with pytest.raises(ValueError, match="exact transcript"):
        AlteredPlanner().message_plan("What happened?", RetrievalScope(task_id="task"), SearchLimits(5, 100, 3, 2, 100, 0, 0))


def test_message_plan_binds_scope_question_and_parts() -> None:
    limits = SearchLimits(5, 100, 3, 2, 100, 0, 0, 1)
    scope = RetrievalScope(task_id="task", session_id="session", agent_id="agent")
    plan = RetrievalPlanner().message_plan("First? Second? Third?", scope, limits)
    assert plan.question == "First? Second? Third?"
    assert plan.parts == ("First?", "Second?", "Third?")
    assert plan.query.scope == scope
    plan.query.scope.task_id = "changed"
    assert plan.query.scope.task_id == "task"
    assert plan.limits == limits
    with pytest.raises(ValueError):
        RetrievalPlanner().message_plan(" ", scope, limits)
    with pytest.raises(ValueError):
        RetrievalPlanner().message_plan("x" * 101, scope, limits)


@pytest.mark.parametrize(
    ("intent", "expected"),
    [
        (RetrievalIntent.CONTINUE_EXECUTION, [MemoryDomain.EXECUTION, MemoryDomain.TRANSCRIPT]),
        (RetrievalIntent.DEBUG_OR_INVESTIGATE, [MemoryDomain.SOLVER, MemoryDomain.EPISODIC, MemoryDomain.SEMANTIC, MemoryDomain.EXECUTION, MemoryDomain.TRANSCRIPT]),
        (RetrievalIntent.ANSWER_WITH_USER_CONTEXT, [MemoryDomain.USER, MemoryDomain.SEMANTIC, MemoryDomain.TRANSCRIPT]),
        (RetrievalIntent.RESUME_TASK, [MemoryDomain.EXECUTION, MemoryDomain.SOLVER, MemoryDomain.TRANSCRIPT]),
        (RetrievalIntent.CONSOLIDATE_CASE, [MemoryDomain.SOLVER, MemoryDomain.EXECUTION, MemoryDomain.TRANSCRIPT]),
    ],
)
def test_intent_domain_order(intent: RetrievalIntent, expected: list[MemoryDomain]) -> None:
    plan = RetrievalPlanner().build_plan(intent=intent, scope=RetrievalScope(task_id="task"))
    assert [query.domain for query in plan.queries] == expected

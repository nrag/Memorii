"""Intent-driven retrieval planner with explicit scope and namespace filters."""

import re
from dataclasses import dataclass

from memorii.core.retrieval.intents import INTENT_DOMAIN_POLICY
from memorii.core.retrieval.message_records import SearchLimits
from memorii.core.retrieval.query_plans import make_query, validity_constrained
from memorii.domain.enums import MemoryDomain
from memorii.domain.retrieval import DomainRetrievalQuery, RetrievalIntent, RetrievalPlan, RetrievalScope, TimeRange


def split_question(question: str) -> tuple[str, ...]:
    parts = tuple(s.strip() for s in re.split(r"(?<=[?？])\s+", question) if s.strip())
    if not parts:
        raise ValueError("Empty question")
    return parts


@dataclass(frozen=True)
class MessagePlan:
    question: str
    limits: SearchLimits
    parts: tuple[str, ...]
    _query_json: str

    @property
    def query(self) -> DomainRetrievalQuery:
        return DomainRetrievalQuery.model_validate_json(self._query_json)


class RetrievalPlanner:
    def message_plan(self, question: str, scope: RetrievalScope, limits: SearchLimits) -> MessagePlan:
        if not question.strip() or len(question.encode("utf-8")) > limits.query_bytes:
            raise ValueError("Invalid question or query byte limit")
        intent = RetrievalIntent.ANSWER_WITH_USER_CONTEXT
        plan = self.build_plan(intent=intent, scope=scope, include_raw_transcript=True, include_candidates=False)
        transcript = [query for query in plan.queries if query.domain == MemoryDomain.TRANSCRIPT]
        if plan.intent != intent or transcript != [make_query(MemoryDomain.TRANSCRIPT, scope, require_raw_transcript=True)]:
            raise ValueError("no exact transcript search plan")
        return MessagePlan(question, limits, split_question(question), transcript[0].model_dump_json())

    def build_plan(
        self,
        *,
        intent: RetrievalIntent,
        scope: RetrievalScope,
        time_range: TimeRange | None = None,
        active_validity_only: bool = False,
        include_raw_transcript: bool = False,
        include_candidates: bool = False,
    ) -> RetrievalPlan:
        queries = []
        freshness = validity_constrained(active_validity_only)
        for domain in INTENT_DOMAIN_POLICY[intent]:
            queries.append(
                make_query(
                    domain,
                    scope,
                    require_raw_transcript=include_raw_transcript and domain == MemoryDomain.TRANSCRIPT,
                    include_candidates=include_candidates,
                    include_time_range=time_range,
                    freshness=freshness,
                )
            )
        return RetrievalPlan(intent=intent, queries=queries)

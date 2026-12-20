"""Direct class boundary. Reference answers and reference sets are unavailable here."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from time import monotonic

from evidence_labeling import Case
from grounded_reader import Mode, Reader, Reading
from grounded_reader.models import Trial
from memorii.core.retrieval.evidence_selection import SelectionMode
from memorii.core.retrieval.message_records import (
    Index,
    ProjectionPolicy,
    digest,
    publish,
)
from memorii.core.retrieval.message_search import (
    IdentifierGap,
    Link,
    Message,
    Scorer,
    SearchLimits,
    SearchResult,
    search_synthetic,
)
from memorii.core.retrieval.planner import MessagePlan, RetrievalPlanner, split_question
from memorii.domain.retrieval import RetrievalScope

from .attempts import Journal
from .projections import build, registration


@dataclass(frozen=True)
class Experiment:
    limits: SearchLimits
    confidence: float
    model: str
    grant: str
    projections: bool


@dataclass(frozen=True)
class Snapshot:
    messages: tuple[Message, ...]
    links: tuple[Link, ...]
    originals: tuple[str, ...]
    capture: str

    def aliases(self) -> dict[str, str]:
        return dict(zip(self.originals, (m.source_id for m in self.messages), strict=True))


def snapshot(case: Case) -> Snapshot:
    rows: list[Message] = []
    edges: list[Link] = []
    original: dict[str, str] = {}
    for occurrence in case.messages:
        if (
            occurrence.scope != case.scope
            or occurrence.language != case.language
            or occurrence.observed_at > case.clock
            or occurrence.source_id in original
        ):
            raise ValueError("Mixed scope, cut or duplicate delivery")
        key = f"s{len(rows) + 1:04d}"
        # Human-readable fixture locators contain clues to the evaluator's intent.
        # Only the attested sender and occurrence links can be used by the reader.
        sender = occurrence.actor_id.rsplit(":", 1)[-1] if occurrence.actor_id else None
        rows.append(Message(key, occurrence.text, occurrence.observed_at, sender, language=case.language))
        if occurrence.origin and occurrence.origin.occurrence_id in original:
            edges.append(Link(key, original[occurrence.origin.occurrence_id], "forward"))
        original[occurrence.source_id] = key
    if not rows or case.cutoff != next(reversed(original)) or case.clock != rows[-1].retained_at:
        raise ValueError("Missing exact end of history")
    return Snapshot(
        tuple(rows),
        tuple(edges),
        tuple(original),
        digest(
            [
                case.digest,
                case.scope,
                case.branch,
                case.language,
                case.clock.isoformat(),
                [m.model_dump(mode="json") for m in case.messages],
            ]
        ),
    )


@dataclass(frozen=True)
class Prediction:
    arm: str
    search: SearchResult
    reading: Reading | None
    retrieval_seconds: float
    reader_seconds: float

    def sealed(self):
        data = asdict(self.search)
        data["messages"] = [m.version for m in self.search.messages]
        return digest([self.arm, data, self.reading.model_dump(mode="json") if self.reading else None])


def _ablate(index: Index | None, snap: Snapshot, arm: str) -> Index | None:
    if index is None or arm not in ("questions", "entities"):
        return index
    rows = tuple(replace(r, pairs=()) if arm == "entities" else replace(r, mentions=()) for r in index.rows)
    return publish(index.policy, snap.messages, rows)


def _cached(fn: Scorer | None) -> Scorer | None:
    # A scoring cache belongs to one question and its exact authorized snapshot.
    if fn is None:
        return None
    cache: dict[tuple[str, tuple[Message, ...]], dict[str, float]] = {}

    def score(question: str, rows: tuple[Message, ...]) -> dict[str, float]:
        key = (question, rows)
        if key not in cache:
            cache[key] = fn(question, rows)
        return cache[key]

    return score


class DirectComparison:
    def __init__(self, experiment: Experiment, journal: Journal | None = None):
        self.experiment = experiment
        self.journal = journal
        self._builds: dict[str, Index | None] = {}

    def preflight(self, case: Case) -> Snapshot:
        return self._preflight(case)[0]

    def _preflight(self, case: Case) -> tuple[Snapshot, MessagePlan]:
        limits = self.experiment.limits
        plan = RetrievalPlanner().message_plan(case.question, RetrievalScope(task_id=case.scope), limits)
        if len(case.messages) > limits.scan or not case.messages:
            raise ValueError("Synthetic history exceeds scan bounds")
        return snapshot(case), plan

    def _discovery(self, case: Case, snap: Snapshot) -> tuple[ProjectionPolicy | None, Index | None]:
        settings = self.experiment
        policy = None
        index = None
        if settings.projections:
            if self.journal is None:
                raise ValueError("No synthetic model authorization")
            policy = ProjectionPolicy(
                case.scope,
                case.branch,
                digest([settings.grant, snap.capture]),
                settings.model,
                registration().registration_digest,
                "recent_ten",
                "integer_percent",
                settings.confidence,
            )
            if snap.capture not in self._builds:
                self._builds[snap.capture] = build(snap.messages, policy, self.journal)
            index = self._builds[snap.capture]
        return policy, index

    def retrieval_trials(
        self, case: Case, *, scorer: Scorer | None = None, rerank: Scorer | None = None
    ) -> tuple[Prediction, ...]:
        """Cross the two opt-in search policies with actual six and twelve message packets."""
        snap, plan = self._preflight(case)
        policy, index = self._discovery(case, snap)
        limits = self.experiment.limits
        if limits.messages != 6 or limits.candidates < 12:
            raise ValueError("Expected a six-message baseline and room for twelve")
        parts = plan.parts
        score, rank = _cached(scorer), _cached(rerank)
        rows = []
        for focused, complementary, name in (
            (False, False, "baseline"),
            (True, False, "focused"),
            (False, True, "complementary"),
            (True, True, "combined"),
        ):
            for count in (6, 12):
                start = monotonic()
                result = search_synthetic(
                    case.question,
                    snap.messages,
                    reference_time=case.clock,
                    links=snap.links,
                    rewrites=parts[: limits.rewrites] if len(parts) > 1 else (),
                    limits=replace(limits, messages=count),
                    mode="isolate",
                    policy=policy,
                    index=index,
                    scorer=score,
                    rerank=rank,
                    focused=focused,
                    complementary=complementary,
                )
                if "optional_channel_unavailable" in result.limitations:
                    raise ValueError("Degraded retrieval cannot be compared")
                rows.append(Prediction(f"{name}_{count}", result, None, monotonic() - start, 0.0))
        return tuple(rows)

    def evaluate(
        self, case: Case, *, scorer: Scorer | None = None, rerank: Scorer | None = None
    ) -> tuple[Prediction, ...]:
        snap, plan = self._preflight(case)
        settings = self.experiment
        parts = plan.parts
        policy, index = self._discovery(case, snap)
        predictions = []
        arms: list[tuple[str, SelectionMode, Mode]] = [("transcript", "ranked", "draft")]
        if settings.projections:
            arms.extend(
                [("raw", "isolate", "routed"), ("questions", "isolate", "routed"), ("entities", "isolate", "routed")]
            )
        arms.extend(
            [
                ("joint", "joint", "draft"),
                ("completed", "complete", "draft"),
                ("isolated", "isolate", "draft"),
                ("reviewed", "isolate", "reviewed"),
                ("routed", "isolate", "routed"),
                ("all_checks", "isolate", "all"),
            ]
        )
        shared: dict[str, SearchResult] = {}

        scorer, rerank = _cached(scorer), _cached(rerank)
        for name, selection, mode in arms:
            start = monotonic()
            control = name in ("transcript", "raw")
            key = name if name in ("raw", "questions", "entities") else selection
            if key not in shared:
                shared[key] = search_synthetic(
                    case.question,
                    snap.messages,
                    reference_time=case.clock,
                    links=snap.links,
                    rewrites=parts[: settings.limits.rewrites] if len(parts) > 1 else (),
                    limits=settings.limits,
                    mode=selection,
                    policy=None if control else policy,
                    index=None if control else _ablate(index, snap, name),
                    scorer=scorer,
                    rerank=rerank,
                )
            result = shared[key]
            predictions.append(self.read(case, snap, name, mode, result, monotonic() - start, parts=parts))
        return tuple(predictions)

    def reader_scope(self, case: Case, snap: Snapshot, result: SearchResult) -> str:
        return digest([
            snap.capture, case.question, asdict(self.experiment), [m.version for m in result.messages],
            [asdict(e) for e in result.links], result.limitations,
        ])

    def read(
        self, case: Case, snap: Snapshot, name: str, mode: Mode, result: SearchResult, retrieval_seconds: float,
        *, parts: tuple[str, ...] | None = None, identifier_gaps: tuple[IdentifierGap, ...] = (),
        evidence_aware: bool = False,
        trial: Trial | None = None,
        use_locations: bool = False,
    ) -> Prediction:
        reading = None
        start = monotonic()
        if self.journal is not None:
            scope = self.reader_scope(case, snap, result)
            if identifier_gaps or evidence_aware:
                scope = digest([scope, evidence_aware, [asdict(gap) for gap in identifier_gaps]])
            reading = Reader(self.journal.reader(scope)).read(
                question=case.question,
                reference_time=case.clock,
                messages=result.messages,
                links=result.links,
                language=case.language,
                parts=parts if parts is not None else split_question(case.question),
                mode=mode,
                limitations=result.limitations,
                identifier_gaps=identifier_gaps,
                evidence_aware=evidence_aware,
                trial=trial,
                use_locations=use_locations,
            )
        return Prediction(name, result, reading, retrieval_seconds, monotonic() - start)

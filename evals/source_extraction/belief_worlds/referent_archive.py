"""Training-only input replay. No archived verdicts, reviewed occurrences or graph answers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    ExtractionResult,
    SourceMessage,
)
from memorii.core.semantic_ingestion.participant_typing import _position
from memorii.core.semantic_ingestion.referent_fields import (
    FieldExamination,
    ReferentSelection,
)
from memorii.core.semantic_ingestion.relationship_evidence import bounds
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldAnswer,
    FieldExaminationReply,
    PopulationReply,
    ReferentChoice,
    ReferentReply,
    relationship_contract,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from . import population_trial as trial
from .candidate_inputs import _read
from .contextual_archive import _REPORT, REPORT_SHA256, load_supplement, load_typed
from .contextual_mentions import ARMS, BASE, catalogue, select
from .contextual_projection import project
from .diagnostic_archive import Cohort
from .discovery_session import _digest
from .offline_comparison import _pinned, _sample
from .participant_comparison import DISCOVER, _hints, _record_view
from .population_binding import _compiler, bind_pair

POPULATION = "contextual-population-live.n7t69rl4/comparison.json"
POPULATION_SHA256 = "a9b596a111fed7fb03c7adc500ce3850ab012057e0ab93f04214d8526e8deab2"


@dataclass(frozen=True)
class Inputs:
    baseline: ExtractionResult
    selector: ReferentSelection
    alternate: ExtractionResult


def inputs(base: Path, cohort: Cohort, schema: BusinessSchema) -> dict[str, Inputs]:
    primary = load_typed(base, cohort, schema)
    alternate = load_supplement(base, cohort, schema)
    archived = _read(_pinned(base / _REPORT, REPORT_SHA256))
    result = {}
    for k, message in cohort.messages.items():
        page, = archived["cases"][k][DISCOVER]["pages"]
        plan = ReferentSelection.prepare(message, (primary[k], alternate[k]), _hints(message, page))
        result[k] = Inputs(primary[k], plan, alternate[k])
    return result


@dataclass(frozen=True)
class Replay:
    selection: ReferentReply
    proposals: tuple[tuple[SchemaPopulation, PopulationReply], ...]

    def transfer(self, compiler: SchemaPopulation) -> tuple[PopulationReply, dict]:
        original, reply = self.proposals[0]
        if original == compiler:
            return reply, {}
        return project(original, compiler, reply)

    def examine(self, page: FieldExamination) -> FieldExaminationReply:
        # Search the other saved predictions for this same occurrence, field and target.
        # No prediction means no archived evidence. It is never a negative assertion.
        keys = {(q.owner, q.slot, target): i for i, q in enumerate(page.questions, 1) for target in q.targets}
        answers: dict[tuple, FieldAnswer] = {}
        for old, reply in self.proposals:
            translated, _ = project(old, page.compiler, reply)
            for link in translated.references:
                question = keys.get((link.owner, link.slot, link.target))
                if question is None:
                    continue
                key = question, link.target, link.modality, link.polarity, link.attribution
                answers.setdefault(key, FieldAnswer(question=question,
                                                    **link.model_dump(exclude={"owner", "slot"})))
        answered = {a.question for a in answers.values()}
        missing = sorted(set(range(1, len(page.questions) + 1)) - answered)
        return FieldExaminationReply(answers=list(answers.values()), insufficient=missing, inapplicable=[])


def proxy(plan: ReferentSelection, primary: ExtractionResult, others: tuple[ExtractionResult, ...]) -> ReferentReply:
    """Prefer independently proposed boundaries. Compete only within an overlapping same-type reading."""
    views = [{bounds(e.span) for e in v.entities} for v in (primary, *others)]
    # Correlated proposals often repeat an expansion without adding information.
    # Keep the incumbent when there is no independent semantic decision.
    ranked = []
    for index, c in enumerate(plan.candidates, 1):
        support = sum(bounds(c.span) in spans for spans in views)
        if c.retained or support >= 2:
            ranked.append((not c.retained, -support, index))
    selected: list[ReferentChoice] = []
    for alternate, _, index in sorted(ranked):
        c = plan.candidates[index - 1]
        # Disjoint repeated mentions and nested different referents may coexist.
        previous = [plan.candidates[s.index - 1] for s in selected]
        if alternate and any(c.span == p.span or (c.label == p.label and c.span.start < p.span.end
                                    and p.span.start < c.span.end) for p in previous):
            continue
        selected.append(ReferentChoice(index=index, quote=c.span.quote, occurrence=_position(plan.message, c.span)))
    discard = sorted(set(range(1, len(plan.candidates) + 1)) - {s.index for s in selected})
    return ReferentReply(selections=selected, discard=discard)


def _replies(message: SourceMessage, old: dict, views: dict[str, ExtractionResult],
             schema: BusinessSchema) -> tuple[tuple[SchemaPopulation, PopulationReply], ...]:
    replies = {}
    for arm in ARMS:
        request = trial._request(message, catalogue(message, views[arm]), schema)
        digest = _digest(request.observation)
        record: dict = {}
        _record_view(record, arm, views[arm])
        saved = old[arm]
        if (saved["input_digest"] != digest or saved["extraction"] != "completed"
                or saved["mentions"] != record[arm]["mentions"]):
            raise ValueError("Archived population source or catalogue mismatch")
        reply = PopulationReply.model_validate(saved["repair"]["reply"])
        if digest in replies:
            if reply != replies[digest][1]:
                raise ValueError("Different replies for shared input")
            continue
        _, _, receipt = bind_pair(request, schema, reply.model_dump_json())
        if _digest(receipt) != _digest(saved["repair"]):
            raise ValueError("Historical population proof changed")
        replies[digest] = _compiler(request, schema), reply
    return tuple(replies.values())


def replay(base: Path, cohort: Cohort, schema: BusinessSchema, plans: dict[str, Inputs]) -> dict[str, Replay]:
    saved = _read(_pinned(base / POPULATION, POPULATION_SHA256))
    if (saved["mode"] != "live" or saved["sources"] != {k: m.digest for k, m in cohort.messages.items()}
            or saved["typing_sha256"] != REPORT_SHA256 or saved["assets"] != trial._inputs()
            or saved["archives"] != cohort.pins or saved["model"] != trial.MODEL.slug
            or saved["labels_sha256"] != cohort.labels["sha256"] or list(saved["cases"]) != list(plans)
            or saved["prompts"]["populate"] != relationship_contract("populate").registration_digest):
        raise ValueError("Incompatible population archive")
    joint = _read(_pinned(base / "direct-situations.wa536zyf/comparison.json", cohort.pins["comparison_sha256"]))
    output = {}
    for k, message in cohort.messages.items():
        grouped = _sample(message, joint["cases"][k]["joint"]).result
        flat = cohort.flat[k]
        previous = select(message, plans[k].baseline, plans[k].alternate, cohort.baseline[k], flat, grouped)
        selection = proxy(plans[k].selector, previous[BASE], (plans[k].alternate, flat, grouped))
        output[k] = Replay(selection, _replies(message, saved["cases"][k], previous, schema))
    return output

"""Keep source occurrences distinct from provisional objects during the direct trial."""
from __future__ import annotations

from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import (
    BusinessSchema,
    SchemaPopulation,
)

from . import population_trial as trial
from .contextual_mentions import BASE, catalogue
from .contextual_population import _verification_key
from .contextual_projection import positions, project
from .contextual_scores import summarize
from .diagnostic_requests import Result
from .object_archive import Control
from .object_population import missing_pages
from .object_trial import _publish
from .occurrence_archive import FrozenObjects
from .participant_comparison import _record_view
from .population_binding import bind_pair
from .population_graph import Question
from .proposition_archive import Inputs
from .proposition_fields import PropositionFields
from .referent_comparison import Trial, _page

GROUPED = "representatives"
LITERAL = "occurrences"
BROAD = "broad"
LOCAL = "constrained"
ARMS = (BASE, GROUPED, LITERAL, BROAD, LOCAL)


def _restore(source: SchemaPopulation, full: SchemaPopulation, reply: PopulationReply) -> PopulationReply:
    # Keep the original owner, target and speaker. Never fan out a claim to every alias.
    restored, missing = project(source, full, reply)
    if missing:
        raise ValueError("Cannot restore an object prediction with a missing typed operand")
    return restored


def _bind(compiler: SchemaPopulation, schema: BusinessSchema, proposal: PopulationReply,
          frozen: Control | None = None) -> tuple[Result, Result, dict]:
    req = trial._request(compiler.message, compiler.mentions, schema)
    raw, fixed, audit = bind_pair(req, schema, proposal.model_dump_json())
    if fixed.discovery is None or (frozen is not None and _verification_key(fixed.discovery) != frozen.key):
        raise ValueError("Restoring literal mentions changed the verified relationship batch")
    return raw, fixed, audit


def _supplement(runner: Trial, plan: Inputs, joint: PopulationReply, fixed: Result,
                archived: list[FieldReference], audit: dict) -> PopulationReply | None:
    pages = missing_pages(plan.original, joint, fixed)
    selection = PropositionFields.prepare(plan.original, plan.propositions, pages)
    return answer_fields(runner, LOCAL, plan, joint, selection, archived, audit)


def answer_fields(runner: Trial, arm: str, plan: Inputs, joint: PopulationReply,
                  selection: PropositionFields, archived: list[FieldReference], audit: dict) -> PopulationReply | None:
    audit.update(selection.audit, pages=[], planned_pages=len(selection.pages),
                 proofs=[p.proof.model_dump() for p in plan.propositions])
    extras: list[FieldReference] = []
    complete = True
    if runner.report["mode"] == "offline":
        # A filtered subset of actual prior answers, never an answer to a new question.
        for page in selection.pages:
            _page(page, plan.selected).check()
        audit["source"] = "filtered_saved_answers"
        extras = archived
    else:
        audit["source"] = "direct"
        for page in selection.pages:
            result = runner.decide(_page(page, plan.selected), [arm], audit["pages"], None)
            if result is None:
                complete = False
            else:
                extras.extend(FieldReference.model_validate(x) for x in result.details["references"])
    keep = [i for i, ref in enumerate(extras) if selection.accepts(ref)]
    audit.update(candidates=len(extras), retained=[i + 1 for i in keep], additional=len(keep))
    if not complete or len(joint.references) + len(keep) > 48:
        audit["outcome"] = "incomplete" if not complete else "reference_budget_exceeded"
        return None
    audit["outcome"] = "complete"
    return PopulationReply(references=[*joint.references, *(extras[i] for i in keep)], values=joint.values)


def _replay(runner: Trial, arm: str, source: SchemaPopulation, proposal: PopulationReply,
            historical: Control) -> Result:
    first, fixed, receipt = _bind(source, runner.schema, proposal, historical)
    _publish(runner, source.message.source_id, arm, (first, fixed), receipt, historical)
    return fixed


def execute(runner: Trial, plans: dict[str, Inputs], controls: dict[str, Control],
            saved: dict[str, FrozenObjects]) -> None:
    for index, (key, plan) in enumerate(plans.items(), 1):
        rows = runner.report["cases"][key] = {a: {} for a in ARMS}
        frozen = saved[key]
        for arm in ARMS:
            view = frozen.representatives if arm == GROUPED else plan.selected
            runner.mentions[arm][key] = view
            _record_view(rows, arm, view)
        rows[GROUPED].update(groups=frozen.groups.model_dump()["groups"],
                             literal_positions=list(positions(frozen.compiler.mentions, plan.original.mentions).values()))
        baseline = controls[key]
        _publish(runner, key, BASE, baseline.pair, baseline.repair, baseline)
        # The two grouped specialists saw precisely the same catalogue. Only scalars change.
        combined = PopulationReply(references=frozen.joint.reply.references, values=frozen.broad.reply.values)
        literal = _restore(frozen.compiler, plan.original, combined)
        broad = _restore(frozen.compiler, plan.original, frozen.broad.reply)
        _replay(runner, GROUPED, frozen.compiler, combined, frozen.joint)
        bound = _replay(runner, LITERAL, plan.original, literal, frozen.joint)
        _replay(runner, BROAD, plan.original, broad, frozen.broad)
        extra = broad.references[len(literal.references):]
        proposed = _supplement(runner, plan, literal, bound, extra, rows[LOCAL].setdefault("coverage", {}))
        if proposed is None:
            rows[LOCAL]["extraction"] = "incomplete"
        else:
            first, fixed, receipt = _bind(plan.original, runner.schema, proposed)
            if fixed.discovery is None:
                raise ValueError("Missing discovery after source binding")
            signature = _verification_key(fixed.discovery)
            prior = {LITERAL: frozen.joint, BROAD: frozen.broad, BASE: baseline}
            match = next((arm for arm, c in prior.items() if c.key == signature), None)
            rows[LOCAL]["identical_to"] = match
            # _publish independently checks the entire batch and sends any change for review.
            _publish(runner, key, LOCAL, (first, fixed), receipt, prior[match] if match else baseline)
        for arm in ARMS:
            for stage in runner.stages.values():
                result = stage[arm].get(key)
                if result is not None and catalogue(plan.original.message, result) != catalogue(
                        plan.original.message, runner.mentions[arm][key]):
                    raise ValueError("Population lost or reordered typed occurrences")
        if not runner.log.preview:
            print(f"{index}/{len(plans)} {key} | constrained "
                  f"{rows[LOCAL].get('verification', rows[LOCAL]['extraction'])}", flush=True)


def summarize_offline(runner: Trial, questions: list[Question]) -> None:
    """Score all recorded decisions. Never score an incomplete screen as a complete history."""
    report = runner.report
    archived = {a: v for a, v in runner.mentions.items() if a != LOCAL}
    views = {s: {a: rows[a] for a in archived} for s, rows in runner.stages.items()}
    summarize(runner.cohort, archived, views, questions, report)
    pair = (BASE, LOCAL)
    candidate = {"cases": report["cases"], "attempts": []}
    stages = {s: {a: rows[a] for a in pair} for s, rows in runner.stages.items() if s != "screened"}
    summarize(runner.cohort, {a: runner.mentions[a] for a in pair}, stages, questions, candidate)
    report["arms"][LOCAL] = candidate["arms"][LOCAL]
    report["arms"][LOCAL]["screening"] = {
        "status": "withheld_until_live",
        "changed_batches": [k for k, rows in report["cases"].items()
                            if rows[LOCAL].get("verification") == "requires_live_review"],
    }
    for name, results in candidate["paired"].items():
        report["paired"][name][LOCAL] = results[LOCAL]
    if candidate["status"] != "complete":
        report["status"] = "partial"

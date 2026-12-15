"""Composition of source-local object, relationship and scalar treatments."""
from __future__ import annotations

from memorii.core.semantic_ingestion.belief_entity_contracts import ExtractionResult
from memorii.core.semantic_ingestion.mention_grouping import MentionGrouping
from memorii.core.semantic_ingestion.relationship_prompts import (
    FieldReference,
    FieldValue,
    PopulationReply,
)
from memorii.core.semantic_ingestion.schema_population import SchemaPopulation

from . import population_trial as trial
from .contextual_mentions import BASE, catalogue
from .contextual_population import _verification_key
from .contextual_projection import project
from .diagnostic_requests import DirectDiagnostic, Result, evidence
from .discovery_session import _digest
from .object_archive import Control, Proxy, nested_proxy
from .object_population import (
    grouping_request,
    missing_pages,
    scalar_plan,
    value_request,
)
from .participant_comparison import _record_view
from .population_binding import bind_pair
from .proposition_archive import Inputs
from .referent_comparison import Trial, _page
from .referent_recovery import approved_view

OBJECTS, LINKS, VALUES, ALL = "objects", "relationships", "properties", "combined"
ARMS = (BASE, OBJECTS, LINKS, VALUES, ALL)


def _joint(runner: Trial, plan: Inputs, compiler: SchemaPopulation, control: Control,
           proxy: Proxy | None, audit: dict) -> PopulationReply | None:
    if compiler == plan.original:
        audit["source"] = "frozen_joint"
        return control.reply
    request = trial._request(compiler.message, compiler.mentions, runner.schema)
    archive = None
    if proxy:
        detached, audit["unavailable_operands"] = project(plan.original, compiler, control.reply)
        archive = detached.model_dump_json()

    def bind(text: str) -> Result:
        raw, repaired, receipt = bind_pair(request, runner.schema, text)
        return Result(raw.view, repaired.discovery, {"reply": receipt["reply"]})

    audit["source"] = "projected" if proxy else "regrouped"
    req = DirectDiagnostic(compiler.message, request.stage, request.observation, bind)
    result = runner.decide(req, [OBJECTS, ALL], audit.setdefault("requests", []), archive)
    return PopulationReply.model_validate(result.details["reply"]) if result else None


def _links(runner: Trial, compiler: SchemaPopulation, view: ExtractionResult, joint: PopulationReply,
           repaired: Result, arm: str, proxy: Proxy | None, audit: dict) -> list[FieldReference] | None:
    pages = missing_pages(compiler, joint, repaired)
    audit.update(questions=sum(len(p.questions) for p in pages),
                 targets=sum(len(q.targets) for p in pages for q in p.questions), pages=[])
    extra = []
    complete = True
    fields = None
    if proxy:
        fields, audit["unavailable_operands"] = proxy.field_projection(compiler)
    for page in pages:
        raw = fields.examine(page).model_dump_json() if fields else None
        result = runner.decide(_page(page, view), [arm], audit["pages"], raw)
        if result is None:
            complete = False
        else:
            extra.extend(FieldReference.model_validate(x) for x in result.details["references"])
    audit["additional"] = len(extra)
    if not complete or len(extra) + len(joint.references) > 48:
        audit["outcome"] = "incomplete" if not complete else "reference_budget_exceeded"
        return None
    audit["outcome"] = "complete"
    return [*joint.references, *extra]


def _values(runner: Trial, compiler: SchemaPopulation, view: ExtractionResult, arm: str,
            proxy: Proxy | None, audit: dict) -> list[FieldValue] | None:
    if not scalar_plan(compiler).fields:
        audit["outcome"] = "no_scalar_fields"
        return []
    raw = None
    if proxy:
        raw, audit["unavailable_operands"] = proxy.scalar_reply(compiler)
    req = value_request(compiler, view)
    result = runner.decide(req, [arm], audit.setdefault("requests", []), raw)
    audit["outcome"] = "complete" if result else "incomplete"
    return [FieldValue.model_validate(x) for x in result.details["values"]] if result else None


def _publish(runner: Trial, key: str, arm: str, pair: tuple[Result, Result],
             repair: dict, control: Control) -> None:
    first, fixed = pair
    graph = fixed.discovery
    if graph is None:
        raise ValueError("Missing proposition graph")
    frozen = _verification_key(graph) == control.key
    row = runner.report["cases"][key][arm]
    row.update(repair=repair, extraction="complete")
    if not frozen and runner.report["mode"] != "offline":
        runner.publish(key, [arm], pair, {})
        return
    runner.stages["original"][arm][key] = first.view
    runner.stages["repaired"][arm][key] = fixed.view
    row.update(original=evidence(first), repaired=evidence(fixed))
    if not frozen:
        row["verification"] = "requires_live_review"
        return
    # Reuse only the entire original ordered batch, including every occurrence and type.
    receipt = {"claims": _digest(evidence(control.pair[1])["relationships"]), "verdicts": control.decisions}
    approved = approved_view(graph, receipt, row["repaired"])
    row.update(verification="frozen_exact", decisions=control.decisions)
    if "screened" in runner.stages:
        runner.stages["screened"][arm][key] = approved.view


def _catalogue(runner: Trial, plan: Inputs, control: Control, proxy: Proxy | None,
               view: ExtractionResult, grouped: bool) -> None:
    key = plan.original.message.source_id
    rows = runner.report["cases"][key]
    primary, links, values = (OBJECTS, ALL, ALL) if grouped else (BASE, LINKS, VALUES)
    for name in dict.fromkeys((primary, links, values)):
        runner.mentions[name][key] = view
        _record_view(rows, name, view)
        rows[name]["catalogue"] = primary
    compiler = SchemaPopulation.prepare(plan.original.message, catalogue(plan.original.message, view), runner.schema)
    req = trial._request(compiler.message, compiler.mentions, runner.schema)
    rows[primary]["joint"] = {}
    joint = _joint(runner, plan, compiler, control, proxy, rows[primary]["joint"])
    if joint is None:
        rows[primary]["extraction"] = rows[links]["extraction"] = "missing_joint"
        return
    if compiler == plan.original:
        first, fixed = control.pair
        repair = control.repair
    else:
        first, fixed, repair = bind_pair(req, runner.schema, joint.model_dump_json())
    _publish(runner, key, primary, (first, fixed), repair, control)
    refs = _links(runner, compiler, view, joint, fixed, links, proxy, rows[links].setdefault("coverage", {}))
    props = _values(runner, compiler, view, values, proxy, rows[values].setdefault("scalar", {}))
    variants = {ALL: (refs, props)} if grouped else {LINKS: (refs, joint.values), VALUES: (joint.references, props)}
    for arm, (references, scalars) in variants.items():
        if references is None or scalars is None:
            rows[arm]["extraction"] = "incomplete"
            continue
        combined = PopulationReply(references=references, values=scalars)
        raw, repaired, audit = bind_pair(req, runner.schema, combined.model_dump_json())
        _publish(runner, key, arm, (raw, repaired), audit, control)


def execute(runner: Trial, plans: dict[str, Inputs], controls: dict[str, Control],
            proxies: dict[str, Proxy]) -> None:
    for index, (key, plan) in enumerate(plans.items(), 1):
        rows = runner.report["cases"][key] = {a: {} for a in ARMS}
        control, proxy = controls[key], proxies.get(key)
        if (runner.report["mode"] == "offline") != (proxy is not None):
            raise ValueError("Mismatched archive and dispatch mode")
        _catalogue(runner, plan, control, proxy, plan.selected, False)
        mentions = plan.original.mentions
        grouped: ExtractionResult | None = plan.selected
        if len({m.label for m in mentions}) < len(mentions):
            req = grouping_request(MentionGrouping(plan.original.message, mentions))
            raw = nested_proxy(plan) if proxy else None
            result = runner.decide(req, [OBJECTS, ALL], rows[OBJECTS].setdefault("grouping", []), raw)
            grouped = result.view if result else None
        else:
            rows[OBJECTS]["grouping"] = []
        if grouped is None:
            rows[OBJECTS]["extraction"] = rows[ALL]["extraction"] = "missing_grouping"
        else:
            _catalogue(runner, plan, control, proxy, grouped, True)
        if not runner.log.preview:
            print(f"{index}/{len(plans)} {key} | " + " | ".join(
                f"{arm} {rows[arm].get('verification', rows[arm]['extraction'])}" for arm in ARMS), flush=True)

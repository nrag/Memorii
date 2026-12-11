"""Score the production and experimental staged Luna workflows against labeled notes."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import TextIO

from luna_prompt_quality import (
    ASSIGNMENT_TYPING_WORKFLOW,
    CLOSURE_WORKFLOW,
    COORDINATION_WORKFLOW,
    ENGLISH_ASSIGNMENT_EDITS_WORKFLOW,
    EVENT_EVALUATION_WORKFLOWS,
    EVENT_SPAN_VARIANT,
    EVENT_SPAN_WORKFLOW,
    PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW,
    PLANNED_GRAPH_DEMONSTRATIONS_SHA256,
    PLANNED_GRAPH_TYPING_WORKFLOW,
    PLANNED_GRAPH_VARIANT,
    RELATIONSHIP_FOLLOWUP_WORKFLOW,
    REPEATED_EVENT_BINDING_WORKFLOW,
    SPAN_CONTROL_WORKFLOWS,
    STANDING_ONE_CALL_WORKFLOW,
    STANDING_PROMPT_ASSETS,
    UNCERTAIN_EVENT_DEMONSTRATIONS_SHA256,
    UNCERTAIN_EVENT_VARIANT,
    UNCERTAIN_EVENT_WORKFLOW,
    coordinated_extraction_prompt,
    variants,
)
from luna_prompt_quality import COMPARISON_REPORTS as _PROMPT_COMPARISON_REPORTS
from luna_prompt_quality import COMPARISON_VARIANTS as _PROMPT_COMPARISONS
from luna_stage_isolation import (
    ISOLATION_WORKFLOWS,
    compare_stages,
    isolation_identity,
    load_assertion_replay,
    rejected_mention_evidence,
)
from luna_workflow_stages import (
    STAGE_VARIANTS,
    StagedLunaResult,
    StagedLunaTransport,
    StageTrace,
)
from stanza_runtime_class_evals import (
    ASSIGNMENT_TYPING_VALIDATION_SHA256,
    ENGLISH_ASSIGNMENT_VALIDATION_SHA256,
    EVENT_INTEGRITY_EVAL_SPLITS,
    PLANNED_ASSIGNMENT_VALIDATION_SHA256,
    STANDING_STANZA_VALIDATION_DIGESTS,
    UNCERTAIN_EVENT_VALIDATION_SHA256,
    graph_scores,
    load_corpus,
    scored_graph_exact,
)

from memorii.core.semantic_ingestion.openai_responses_project_assertions import (
    OpenAIResponsesSdkFactory,
)
from memorii.core.semantic_ingestion.stanza_luna_fewshot import (
    luna_graph_contract,
    luna_graph_examples,
)
from memorii.core.semantic_ingestion.stanza_only_candidate import (
    create_stanza_only_candidate,
)
from memorii.core.semantic_ingestion.stanza_only_luna_transport import (
    StanzaOnlyLunaTransport,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import StanzaOnlyRequestV1


def evaluate(notes, *, transport: StanzaOnlyLunaTransport | StagedLunaTransport, selection_digest: str):
    totals: dict[str, Counter] = {group: Counter() for group in ("all", "en", "es")}
    cases = []
    for note in notes:
        source = note["text"]
        request = StanzaOnlyRequestV1.for_source(
            source_id=note["id"], source_digest=sha256(source.encode("utf-8")).hexdigest(),
            source_text=source, language=note["language"], selection_digest=selection_digest,
        )
        # The direct evaluator has no persistent host lease.
        started = perf_counter()
        result = transport(request, source_text=source, permit=lambda: True)
        if isinstance(result, StagedLunaResult):
            stages = result.stages
            mention_response = result.mention_response_bytes
        else:
            stages = (StageTrace("graph", result.outcome, int(result.dispatched), (perf_counter() - started) * 1_000),)
            mention_response = result.response_bytes
        proposal = result.proposal
        candidate = None
        if proposal is not None:
            candidate = create_stanza_only_candidate(
                source_id=request.source_id, source_digest=request.source_digest, source_text=source,
                source_start=0, source_end=len(source), language=request.language,
                selection_digest=request.selection_digest, origin="luna", proposal=proposal,
            )
        elapsed_ms = round((perf_counter() - started) * 1_000, 3)
        attempts = sum(stage.provider_attempts for stage in stages)
        binding_rejections = list(candidate.rejected_members) if candidate is not None else []
        counts = graph_scores(note, candidate)
        exact = (result.outcome in ("accepted", "abstained") and candidate is not None
                 and not result.rejected_members and not binding_rejections
                 and scored_graph_exact(counts))
        for group in ("all", note["language"]):
            summary = totals.setdefault(group, Counter())
            summary.update(counts)
            summary["notes"] += 1
            summary["provider_attempts"] += attempts
            summary["elapsed_ms"] += elapsed_ms
            summary[f"outcome_{result.outcome}"] += 1
            summary["scored_graph_exact_notes"] += int(exact)
            for stage in stages:
                summary[f"{stage.stage}_provider_attempts"] += stage.provider_attempts
                summary[f"{stage.stage}_elapsed_ms"] += stage.elapsed_ms
                summary[f"{stage.stage}_outcome_{stage.outcome}"] += 1
        cases.append({
            "id": note["id"], "language": note["language"],
            "transport_outcome": result.outcome, "provider_attempts": attempts, "elapsed_ms": elapsed_ms,
            "stages": [{**asdict(stage), "elapsed_ms": round(stage.elapsed_ms, 3)} for stage in stages],
            "transport_rejected_members": [asdict(item) for item in result.rejected_members],
            "rejected_mention_evidence": rejected_mention_evidence(result.rejected_members, mention_response, source),
            "binding_rejected_members": binding_rejections,
            "proposal": proposal.model_dump(mode="json") if proposal is not None else None,
            "candidate": candidate.model_dump(mode="json") if candidate is not None else None,
            "scored_graph_exact": exact, **counts,
        })
        print(f"{len(cases)}/{len(notes)} {note['id']} {result.outcome}, "
              f"{counts['matched_directed_edges']}/{counts['expected_edges']} directed edges, {attempts} calls", flush=True)
    scores = {
        group: {metric: round(counts[metric], 3) if metric.endswith("elapsed_ms") else counts[metric]
                for metric in totals["all"]}
        for group, counts in totals.items()
    }
    return {"scores": scores, "cases": cases}


_REPORT_NAMES = {"one-call": "direct-one-call.json", "two-step": "direct-two-step.json", "compare": "direct-comparison.json"}
_HYBRID_NAMES = {"one-call": "direct-one-call.json", "two-step": "direct-two-step.json",
                 "luna-stanza": "direct-luna-stanza.json", "compare-hybrid": "direct-hybrid-comparison.json"}
_PROMPT_ORDER_NAMES = {"original": "direct-prompt-original.json", "reordered": "direct-prompt-reordered.json",
                       "compare-prompt-order": "direct-prompt-order.json"}
_ENTITY_TYPING_NAMES = {"original": "direct-entity-typing-original.json", "typing": "direct-entity-typing-candidate.json",
                        "compare-entity-typing": "direct-entity-typing.json"}
_FEW_SHOT_NAMES = {"original": "direct-few-shot-original.json", "few-shot": "direct-few-shot-candidate.json",
                   "compare-few-shot": "direct-few-shot.json"}
_PROMPT_QUALITY_VARIANTS = tuple(variant for variants in _PROMPT_COMPARISONS.values() for variant in variants)
_LIMITATIONS = [
    "scores measure unverified candidates",
    "literal-valued edges, corrections and retractions are unscored",
    "directed endpoint matches do not establish predicate meaning",
]


def _sha256_json(value: object) -> str:
    return sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


@contextmanager
def _reserve_outputs(paths: dict[str, Path]):
    with ExitStack() as stack:
        outputs: dict[str, TextIO] = {}
        try:
            for workflow, path in paths.items():
                outputs[workflow] = stack.enter_context(path.open("x", encoding="utf-8"))
        except OSError:
            stack.close()
            for workflow in outputs:
                paths[workflow].unlink()
            raise
        yield outputs


def _save(report: dict, stream: TextIO) -> None:
    json.dump(report, stream, indent=2)
    stream.write("\n")


def _live_credential() -> str | None:
    return os.environ.get("OPENAI_API_KEY")


def _compare(common: dict, reports: dict[str, dict]) -> dict:
    scores = {workflow: report["scores"] for workflow, report in reports.items()}
    omit_case_fields = {"id", "language", "proposal", "candidate"}
    cases = [
        {"id": first["id"], "language": first["language"],
         "one-call": {key: value for key, value in first.items() if key not in omit_case_fields},
         "two-step": {key: value for key, value in second.items() if key not in omit_case_fields}}
        for first, second in zip(reports["one-call"]["cases"], reports["two-step"]["cases"], strict=True)
    ]
    return {
        **common,
        "evaluation": "direct_luna_workflow_comparison",
        "workflow": "compare",
        "variant_reports": {workflow: _REPORT_NAMES[workflow] for workflow in reports},
        "prompt_assets": {workflow: report["prompt_assets"] for workflow, report in reports.items()},
        "execution_order": list(reports),
        "limitations": _LIMITATIONS,
        "scores": scores,
        "cases": cases,
    }


def _compare_hybrid(common: dict, reports: dict[str, dict]) -> dict:
    comparison = _compare(common, {key: reports[key] for key in ("one-call", "two-step")})
    hybrid = reports["luna-stanza"]
    comparison["workflow"] = "compare-hybrid"
    comparison["variant_reports"] = {key: _HYBRID_NAMES[key] for key in reports}
    comparison["prompt_assets"]["luna-stanza"] = hybrid["prompt_assets"]
    comparison["execution_order"] = list(reports)
    comparison["scores"]["luna-stanza"] = hybrid["scores"]
    comparison["additional_hybrid_provider_attempts"] = 0
    omitted = {"id", "language", "proposal", "candidate"}
    for result, row in zip(comparison["cases"], hybrid["cases"], strict=True):
        if (result["id"], result["language"]) != (row["id"], row["language"]):
            raise ValueError("hybrid case order differs from comparison")
        result["luna-stanza"] = {key: value for key, value in row.items() if key not in omitted}
    return comparison


def _compare_prompt_variants(common: dict, reports: dict[str, dict], *, variant: str, workflow: str,
                             names: dict[str, str], notes: list[dict], control: str = "original") -> dict:
    omitted = {"id", "language", "proposal", "candidate"}
    cases = []
    paired = {language: Counter() for language in ("all", "en", "es")}
    typing_totals = {arm: {group: Counter() for group in ("all", "en", "es")} for arm in reports}
    for note, original, changed in zip(notes, reports[control]["cases"], reports[variant]["cases"], strict=True):
        if (original["id"], original["language"]) != (changed["id"], changed["language"]):
            raise ValueError("prompt comparison case identities differ")
        first, second = original["scored_graph_exact"], changed["scored_graph_exact"]
        result = "both_pass" if first and second else f"{variant}_only" if second else f"{control}_only" if first else "neither"
        for group in ("all", original["language"]):
            paired[group][result] += 1
        item = {"id": original["id"], "language": original["language"], "paired_result": result,
                control: {key: value for key, value in original.items() if key not in omitted},
                variant: {key: value for key, value in changed.items() if key not in omitted}}
        if variant in ("typing", "few-shot", *_PROMPT_QUALITY_VARIANTS):
            from stanza_runtime_class_evals import candidate_graph, labeled_graph

            from memorii.core.semantic_ingestion.stanza_only_candidate import (
                StanzaOnlyCandidateV1,
            )

            expected = labeled_graph(note["expected"]).entities
            for arm, row in ((control, original), (variant, changed)):
                candidate = (StanzaOnlyCandidateV1.model_validate_json(json.dumps(row["candidate"]))
                             if row["candidate"] is not None else None)
                actual = candidate_graph(candidate).entities
                actual_spans = {(start, end) for _, start, end in actual}
                span_matches = sum((start, end) in actual_spans for _, start, end in expected)
                typed_matches = len(expected & actual)
                diagnostic = {"expected_mentions": len(expected), "matched_spans": span_matches,
                              "matched_typed_spans": typed_matches,
                              "right_span_wrong_type": span_matches - typed_matches}
                item[arm]["entity_typing_diagnostic"] = diagnostic
                for group in ("all", original["language"]):
                    typing_totals[arm][group].update(diagnostic)
        cases.append(item)
    evaluations = {"reordered": "direct_luna_prompt_order_comparison", "typing": "direct_luna_entity_typing_comparison",
                   "few-shot": "direct_luna_few_shot_comparison",
                   **dict.fromkeys(_PROMPT_QUALITY_VARIANTS, "direct_luna_prompt_quality_pair")}
    comparison = {**common, "evaluation": evaluations[variant], "workflow": workflow,
            "variant_reports": {key: names[key] for key in reports},
            "prompt_assets": {key: value["prompt_assets"] for key, value in reports.items()},
            "execution_order": list(reports), "scores": {key: value["scores"] for key, value in reports.items()},
            "paired_exact_graphs": {key: dict(value) for key, value in paired.items()},
            "limitations": _LIMITATIONS, "cases": cases}
    if variant in ("typing", "few-shot", *_PROMPT_QUALITY_VARIANTS):
        comparison["entity_typing_diagnostics"] = {arm: {group: dict(counts) for group, counts in groups.items()}
                                                    for arm, groups in typing_totals.items()}
    return comparison


def _undeclared_relationship_references(row):
    proposal = row["proposal"]
    if proposal is None:
        return []
    declared = {mention["local_id"] for mention in proposal["mentions"]}
    declared.update(member["local_id"] for member in row["transport_rejected_members"] if member["kind"] == "mention")
    dangling = []
    for fact in proposal["facts"]:
        references = (fact["subject_entity_ref"], fact["object"].get("entity_ref"), fact["attributed_to_entity_ref"])
        missing = tuple(dict.fromkeys(ref for ref in references if ref is not None and ref not in declared))
        if missing:
            dangling.append({"relationship_id": fact["local_id"], "missing_mention_ids": missing})
    return dangling


def _repeated_bound_completions(row):
    candidate = row["candidate"]
    if candidate is None:
        return []
    completed_ids = {state["local_id"] for state in candidate["proposal"]["action_states"]
                     if state["state_id"].casefold() == "completed"}
    by_span = {}
    for quote in candidate["quotes"]:
        if quote["field"] == "action" and quote["member_id"] in completed_ids:
            by_span.setdefault((quote["start"], quote["end"]), []).append(quote["member_id"])
    return [{"start": start, "end": end, "state_ids": ids} for (start, end), ids in by_span.items() if len(ids) > 1]


def _compare_prompt_quality(common, reports, notes, paths, workflow):
    names = _PROMPT_COMPARISON_REPORTS[workflow]
    pairs = {}
    for variant in _PROMPT_COMPARISONS[workflow]:
        control = (PLANNED_GRAPH_VARIANT if workflow == ENGLISH_ASSIGNMENT_EDITS_WORKFLOW
                   and variant != PLANNED_GRAPH_VARIANT else "original")
        paired_reports = {key: reports[key] for key in (control, variant)}
        pair = _compare_prompt_variants(common, paired_reports, variant=variant, workflow=workflow,
                                        names=names, notes=notes, control=control)
        comparison = {key: pair[key] for key in ("paired_exact_graphs", "entity_typing_diagnostics", "cases")}
        if workflow == ENGLISH_ASSIGNMENT_EDITS_WORKFLOW:
            comparison["control_arm"] = control
        if workflow in (CLOSURE_WORKFLOW, COORDINATION_WORKFLOW, *EVENT_EVALUATION_WORKFLOWS):
            totals = {}
            for arm, report in paired_reports.items():
                counts = Counter(dict.fromkeys(("all", "en", "es"), 0))
                for case, row in zip(pair["cases"], report["cases"], strict=True):
                    dangling = _undeclared_relationship_references(row)
                    case[arm]["undeclared_relationship_references"] = dangling
                    counts["all"] += len(dangling)
                    counts[case["language"]] += len(dangling)
                totals[arm] = dict(counts)
            comparison["undeclared_relationship_totals"] = totals
        if workflow in EVENT_EVALUATION_WORKFLOWS:
            repeated_totals = {}
            for arm, report in paired_reports.items():
                counts = Counter(dict.fromkeys(("all", "en", "es"), 0))
                for case, row in zip(pair["cases"], report["cases"], strict=True):
                    repeated = _repeated_bound_completions(row)
                    case[arm]["repeated_bound_completions"] = repeated
                    extras = sum(len(group["state_ids"]) - 1 for group in repeated)
                    counts["all"] += extras
                    counts[case["language"]] += extras
                repeated_totals[arm] = dict(counts)
            comparison["repeated_bound_completion_totals"] = repeated_totals
        pairs[variant] = comparison
    return {**common, "evaluation": "direct_luna_prompt_quality_comparison", "workflow": workflow,
            "execution_order": list(reports), "variant_reports": {key: names[key] for key in reports},
            "arm_report_sha256": {key: sha256(paths[key].read_bytes()).hexdigest() for key in reports},
            "prompt_assets": {key: report["prompt_assets"] for key, report in reports.items()},
            "scores": {key: report["scores"] for key, report in reports.items()}, "comparisons": pairs,
            "limitations": _LIMITATIONS}


def main(
    argv: Sequence[str] | None = None, *, sdk_factory: OpenAIResponsesSdkFactory | None = None,
    credential_resolver: Callable[[], str | None] | None = None, hybrid_analyzer=None,
) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path(__file__).with_name("labels.jsonl"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--model", default=os.environ.get("MEMORII_EXTRACTION_MODEL", "gpt-6-luna"))
    parser.add_argument("--workflow", choices=(*_REPORT_NAMES, "compare-hybrid", "replay-hybrid",
                                                "compare-prompt-order", "compare-entity-typing",
                                                "compare-few-shot", *_PROMPT_COMPARISONS,
                                                STANDING_ONE_CALL_WORKFLOW, *ISOLATION_WORKFLOWS), default="one-call")
    parser.add_argument("--baseline", choices=("current", "persona"), default="current")
    parser.add_argument("--stanza-config", type=Path, help="Stanza language pack configuration")
    parser.add_argument("--stanza-assets", type=Path, help="Stanza language pack asset root")
    parser.add_argument("--one-call-report", type=Path, help="saved one-call report for replay-hybrid")
    parser.add_argument("--mention-report", type=Path, help="verified mention comparison report for compare-assertions")
    parser.add_argument("--catalogue-variant", choices=STAGE_VARIANTS, help="mention report arm to replay (default: candidate)")
    args = parser.parse_args(argv)
    print(f"Selected direct workflow: {args.workflow}", flush=True)
    compares_prompt_quality = args.workflow in _PROMPT_COMPARISONS
    standing_one_call = args.workflow == STANDING_ONE_CALL_WORKFLOW
    uncertain_event_comparison = args.workflow == UNCERTAIN_EVENT_WORKFLOW
    planned_validation_digest = {
        PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW: PLANNED_ASSIGNMENT_VALIDATION_SHA256,
        ENGLISH_ASSIGNMENT_EDITS_WORKFLOW: ENGLISH_ASSIGNMENT_VALIDATION_SHA256,
    }.get(args.workflow)
    checks_assignment_and_typing = args.workflow in (ASSIGNMENT_TYPING_WORKFLOW, PLANNED_GRAPH_TYPING_WORKFLOW)
    uses_standing_prompt = args.workflow in (STANDING_ONE_CALL_WORKFLOW, REPEATED_EVENT_BINDING_WORKFLOW,
                                             ASSIGNMENT_TYPING_WORKFLOW, PLANNED_GRAPH_TYPING_WORKFLOW,
                                             PLANNED_ASSIGNMENT_CONFIRMATION_WORKFLOW,
                                             ENGLISH_ASSIGNMENT_EDITS_WORKFLOW, UNCERTAIN_EVENT_WORKFLOW)
    uses_event_prompt = args.workflow in EVENT_EVALUATION_WORKFLOWS or standing_one_call
    if (compares_prompt_quality or standing_one_call) and args.baseline != "persona":
        parser.error(f"{args.workflow} requires the frozen --baseline persona")
    uses_hybrid = args.workflow in ("compare-hybrid", "replay-hybrid")
    if uses_hybrid and hybrid_analyzer is None and (args.stanza_config is None or args.stanza_assets is None):
        parser.error("hybrid workflows require --stanza-config and --stanza-assets")
    if args.workflow == "replay-hybrid" and args.one_call_report is None:
        parser.error("replay-hybrid requires --one-call-report")
    if args.workflow != "replay-hybrid" and args.one_call_report is not None:
        parser.error("--one-call-report applies only to replay-hybrid")
    isolated = args.workflow in ISOLATION_WORKFLOWS
    if args.workflow == "compare-assertions":
        if args.mention_report is None:
            parser.error("--workflow compare-assertions requires --mention-report")
    elif args.mention_report is not None or args.catalogue_variant is not None:
        parser.error("--mention-report and --catalogue-variant apply only to --workflow compare-assertions")
    if isolated and args.baseline != "current":
        parser.error("--baseline persona applies only to the full Luna workflows")
    if credential_resolver is None and not isolated and args.workflow != "replay-hybrid":
        if not _live_credential():
            parser.error("Set OPENAI_API_KEY privately in your shell")
        credential_resolver = _live_credential

    notes, corpus_digest = load_corpus(args.corpus)
    eval_split = EVENT_INTEGRITY_EVAL_SPLITS.get(corpus_digest)
    if uncertain_event_comparison != (corpus_digest == UNCERTAIN_EVENT_VALIDATION_SHA256):
        parser.error(f"{UNCERTAIN_EVENT_WORKFLOW} requires its dedicated frozen validation corpus")
    if uncertain_event_comparison:
        eval_split = "validation"
    if corpus_digest in STANDING_STANZA_VALIDATION_DIGESTS:
        if not standing_one_call:
            parser.error("the standing Stanza validation corpus requires standing-one-call")
        eval_split = "validation"
    if planned_validation_digest is not None:
        if corpus_digest != planned_validation_digest:
            parser.error(f"{args.workflow} requires its frozen validation corpus")
        eval_split = "validation"
    if checks_assignment_and_typing:
        if corpus_digest == ASSIGNMENT_TYPING_VALIDATION_SHA256:
            eval_split = "validation"
        if eval_split != "validation":
            parser.error(f"{args.workflow} requires a frozen validation split")
    if uses_event_prompt and eval_split is None:
        parser.error(f"{args.workflow} requires the frozen validation or test corpus")
    if args.limit is not None and not 1 <= args.limit <= len(notes):
        parser.error(f"--limit must be between 1 and {len(notes)}")
    selected = notes[:args.limit]
    must_run_full_split = (standing_one_call or uncertain_event_comparison or checks_assignment_and_typing
                           or planned_validation_digest is not None)
    if must_run_full_split and len(selected) != len(notes):
        parser.error(f"{args.workflow} requires the full selected split")
    prepared_analyzer = None
    preparation_ms = 0.0
    if args.workflow == "compare-hybrid":
        from luna_stanza_hybrid import create_analyzer

        started = perf_counter()
        prepared_analyzer = hybrid_analyzer or create_analyzer(args.stanza_config, args.stanza_assets)
        prepared_analyzer.prepare(note["language"] for note in selected)
        preparation_ms = round((perf_counter() - started) * 1000, 3)
    if args.workflow == "replay-hybrid":
        from luna_stanza_hybrid import create_analyzer, replay

        baseline = json.loads(args.one_call_report.read_text(encoding="utf-8"))
        selected_digest = _sha256_json([(note["id"], note["language"]) for note in selected])
        if (baseline.get("evaluation") != "direct_luna_class" or baseline.get("workflow") != "one-call"
                or baseline.get("corpus_sha256") != corpus_digest
                or baseline.get("selected_notes_sha256") != selected_digest):
            parser.error("one-call report does not match the selected corpus and notes")
        analyzer = hybrid_analyzer or create_analyzer(args.stanza_config, args.stanza_assets)
        report = {**{key: baseline[key] for key in ("mode", "model", "corpus_sha256", "complete", "selection_digest",
                                                    "selected_notes_sha256", "baseline", "baseline_prompt_assets")},
                  "evaluation": "direct_luna_class", "workflow": "luna-stanza",
                  "prompt_assets": baseline["prompt_assets"],
                  "limitations": ["replays saved typed proposals and preserves upstream rejections", *_LIMITATIONS],
                  **replay(selected, baseline, analyzer)}
        try:
            with _reserve_outputs({"luna-stanza": args.output}) as outputs:
                _save(report, outputs["luna-stanza"])
        except FileExistsError as error:
            parser.error(f"Report already exists at {error.filename}")
        print(f"Report saved to {args.output}")
        return
    if isolated:
        identity = isolation_identity(
            selected, corpus_digest=corpus_digest, complete=len(selected) == len(notes), model=args.model,
            mode="controlled" if sdk_factory is not None else "live",
        )
        try:
            replay = (load_assertion_replay(args.mention_report, selected, identity, args.catalogue_variant or "candidate")
                      if args.mention_report is not None else None)
        except (OSError, ValueError) as error:
            parser.error(f"Cannot replay --mention-report: {error}")
        if credential_resolver is None:
            if not _live_credential():
                parser.error("Set OPENAI_API_KEY privately in your shell")
            credential_resolver = _live_credential
        try:
            with _reserve_outputs({args.workflow: args.output}) as outputs:
                report = compare_stages(selected, identity=identity, sdk_factory=sdk_factory,
                                        credential_resolver=credential_resolver, replay=replay)
                if replay is not None:
                    report["limitations"] = [*_LIMITATIONS, "catalogue eligibility is a span-coverage diagnostic"]
                _save(report, outputs[args.workflow])
        except FileExistsError as error:
            parser.error(f"Report already exists at {error.filename}")
        print(f"Report saved to {args.output}")
        return

    contract = luna_graph_contract()
    examples = luna_graph_examples()
    baseline_factory = sdk_factory
    if args.baseline == "persona":
        from luna_persona_baseline import persona_baseline, persona_sdk_factory

        contract, examples = persona_baseline()
        baseline_factory = persona_sdk_factory(contract, examples, sdk_factory)
    if args.workflow == "compare-few-shot" or compares_prompt_quality or standing_one_call:
        from luna_entity_typing import typing_contract
        from luna_persona_baseline import persona_sdk_factory

        contract = typing_contract(contract)
        if compares_prompt_quality or standing_one_call:
            from luna_few_shot import candidate_examples, relationship_examples, standing_relationship_examples

            examples = candidate_examples(examples)
        if uses_event_prompt or args.workflow == COORDINATION_WORKFLOW:
            from luna_prompt_quality import relationship_closure_baseline

            contract, examples = relationship_closure_baseline(contract, examples)
        if uses_event_prompt:
            contract = coordinated_extraction_prompt(contract)
        if args.workflow in SPAN_CONTROL_WORKFLOWS or standing_one_call:
            contract, examples = variants(contract, examples, workflow=EVENT_SPAN_WORKFLOW)[EVENT_SPAN_VARIANT]
        if args.workflow == RELATIONSHIP_FOLLOWUP_WORKFLOW or uses_standing_prompt:
            examples = relationship_examples(examples)
        if uses_standing_prompt:
            examples = standing_relationship_examples(examples)
        baseline_factory = persona_sdk_factory(contract, examples, sdk_factory)
    demonstrations_digest = _sha256_json(examples)
    baseline_assets = {
        "prompt_ref": contract.runtime_registration.prompt_ref,
        "prompt_registration_digest": contract.registration_digest,
        "system_prompt_sha256": sha256(contract.system_template.encode("utf-8")).hexdigest(),
        "output_schema_sha256": _sha256_json(contract.output_schema),
        "demonstration_messages_sha256": demonstrations_digest,
    }
    if uses_standing_prompt and baseline_assets != STANDING_PROMPT_ASSETS:
        parser.error("The standing prompt no longer matches the frozen validation baseline")
    reordered_factory = None
    reordered_assets = None
    quality_variants = {}
    if compares_prompt_quality:
        for variant, (variant_contract, variant_examples) in variants(contract, examples, workflow=args.workflow).items():
            variant_demonstrations_digest = _sha256_json(variant_examples)
            if (planned_validation_digest is not None and variant == PLANNED_GRAPH_VARIANT
                    and variant_demonstrations_digest != PLANNED_GRAPH_DEMONSTRATIONS_SHA256):
                parser.error("The planned-assignment demonstrations no longer match the frozen candidate")
            if (variant == UNCERTAIN_EVENT_VARIANT
                    and variant_demonstrations_digest != UNCERTAIN_EVENT_DEMONSTRATIONS_SHA256):
                parser.error("The uncertain-event demonstrations no longer match the frozen candidate")
            quality_variants[variant] = (
                persona_sdk_factory(variant_contract, variant_examples, sdk_factory),
                {**baseline_assets, "prompt_registration_digest": variant_contract.registration_digest,
                 "system_prompt_sha256": sha256(variant_contract.system_template.encode("utf-8")).hexdigest(),
                 "demonstration_messages_sha256": variant_demonstrations_digest},
            )
    if args.workflow in ("compare-prompt-order", "compare-entity-typing", "compare-few-shot"):
        from luna_persona_baseline import persona_sdk_factory

        if args.workflow == "compare-prompt-order":
            from luna_prompt_order import reorder_contract

            reordered = reorder_contract(contract)
            candidate_examples = examples
        elif args.workflow == "compare-entity-typing":
            from luna_entity_typing import typing_contract

            reordered = typing_contract(contract)
            candidate_examples = examples
        else:
            from luna_few_shot import candidate_examples as build_few_shot_examples

            reordered = contract
            candidate_examples = build_few_shot_examples(examples)
        reordered_factory = persona_sdk_factory(reordered, candidate_examples, sdk_factory)
        reordered_assets = {**baseline_assets, "prompt_registration_digest": reordered.registration_digest,
                            "system_prompt_sha256": sha256(reordered.system_template.encode("utf-8")).hexdigest(),
                            "demonstration_messages_sha256": _sha256_json(candidate_examples)}
    selection_identity = (
        f"direct-luna-eval\0{args.model}\0{corpus_digest}\0"
        f"{contract.registration_digest}\0{demonstrations_digest}"
    )
    selection_digest = sha256(selection_identity.encode("utf-8")).hexdigest()
    common = {
        "mode": "controlled" if sdk_factory is not None else "live",
        "model": args.model,
        "corpus_sha256": corpus_digest,
        "complete": len(selected) == len(notes),
        "selection_digest": selection_digest,
        "selected_notes_sha256": _sha256_json([(note["id"], note["language"]) for note in selected]),
        "baseline": args.baseline,
        "baseline_prompt_assets": baseline_assets,
    }
    if eval_split is not None:
        common["eval_split"] = eval_split

    def authorized(request: StanzaOnlyRequestV1) -> bool:
        return request.selection_digest == selection_digest

    paths = ({workflow: args.output.with_name(name) for workflow, name in _REPORT_NAMES.items()}
             if args.workflow == "compare" else
             {workflow: args.output.with_name(name) for workflow, name in _HYBRID_NAMES.items()}
             if args.workflow == "compare-hybrid" else
             {workflow: args.output.with_name(name) for workflow, name in _PROMPT_ORDER_NAMES.items()}
             if args.workflow == "compare-prompt-order" else
             {workflow: args.output.with_name(name) for workflow, name in _ENTITY_TYPING_NAMES.items()}
             if args.workflow == "compare-entity-typing" else
             {workflow: args.output.with_name(name) for workflow, name in _FEW_SHOT_NAMES.items()}
             if args.workflow == "compare-few-shot" else
             {workflow: args.output.with_name(name) for workflow, name in _PROMPT_COMPARISON_REPORTS[args.workflow].items()}
             if compares_prompt_quality else {args.workflow: args.output})
    assert credential_resolver is not None
    reports: dict[str, dict] = {}
    try:
        with _reserve_outputs(paths) as outputs:
            for workflow in outputs:
                if workflow == "compare":
                    _save(_compare(common, reports), outputs[workflow])
                    continue
                if workflow == "compare-hybrid":
                    _save(_compare_hybrid(common, reports), outputs[workflow])
                    continue
                if workflow == "compare-prompt-order":
                    _save(_compare_prompt_variants(common, reports, variant="reordered", workflow=workflow,
                                                   names=_PROMPT_ORDER_NAMES, notes=selected), outputs[workflow])
                    continue
                if workflow == "compare-entity-typing":
                    _save(_compare_prompt_variants(common, reports, variant="typing", workflow=workflow,
                                                   names=_ENTITY_TYPING_NAMES, notes=selected), outputs[workflow])
                    continue
                if workflow == "compare-few-shot":
                    _save(_compare_prompt_variants(common, reports, variant="few-shot", workflow=workflow,
                                                   names=_FEW_SHOT_NAMES, notes=selected), outputs[workflow])
                    continue
                if compares_prompt_quality and workflow == args.workflow:
                    for arm in reports:
                        outputs[arm].flush()
                    _save(_compare_prompt_quality(common, reports, selected, paths, workflow), outputs[workflow])
                    continue
                if workflow == "luna-stanza":
                    from luna_stanza_hybrid import replay

                    print("Evaluating luna-stanza using the same one-call proposals", flush=True)
                    results = replay(selected, reports["one-call"], prepared_analyzer)
                    report = {**common, "evaluation": "direct_luna_class", "workflow": workflow,
                              "prompt_assets": reports["one-call"]["prompt_assets"],
                              "stanza_preparation_elapsed_ms": preparation_ms,
                              "limitations": ["shared one-call proposals; zero additional provider calls", *_LIMITATIONS],
                              **results}
                    reports[workflow] = report
                    _save(report, outputs[workflow])
                    continue
                transport: StanzaOnlyLunaTransport | StagedLunaTransport
                if workflow in ("one-call", STANDING_ONE_CALL_WORKFLOW, "original", "reordered", "typing", "few-shot",
                                *_PROMPT_QUALITY_VARIANTS):
                    order_assets = reordered_assets if workflow in ("reordered", "typing", "few-shot") else baseline_assets
                    factory = reordered_factory if workflow in ("reordered", "typing", "few-shot") else baseline_factory
                    if workflow in quality_variants:
                        factory, order_assets = quality_variants[workflow]
                    transport = StanzaOnlyLunaTransport(
                        model=args.model, is_authorized=authorized,
                        credential_resolver=credential_resolver,
                        sdk_factory=factory,
                    )
                    assets = {"graph": order_assets}
                    prompt_metadata = order_assets
                    dispatch_limit = "one Luna dispatch allowed per note"
                else:
                    transport = StagedLunaTransport(
                        model=args.model, is_authorized=authorized,
                        credential_resolver=credential_resolver, sdk_factory=sdk_factory,
                    )
                    assets = transport.prompt_fingerprints()
                    prompt_metadata = {}
                    dispatch_limit = "up to two Luna dispatches allowed per note"
                print(f"Evaluating {workflow}", flush=True)
                results = evaluate(selected, transport=transport, selection_digest=selection_digest)
                report = {
                    **common, **prompt_metadata, "evaluation": "direct_luna_class", "workflow": workflow,
                    "prompt_assets": assets, "limitations": [dispatch_limit, *_LIMITATIONS], **results,
                }
                reports[workflow] = report
                _save(report, outputs[workflow])
    except FileExistsError as error:
        parser.error(f"Report already exists at {error.filename}")
    for path in paths.values():
        print(f"Report saved to {path}")
    if args.workflow in ("compare", "compare-hybrid"):
        for group in ("en", "es", "all"):
            first = reports["one-call"]["scores"][group]
            second = reports["two-step"]["scores"][group]
            print(f"{group.upper()} exact notes and calls | "
                  f"one-call {first['scored_graph_exact_notes']}/{first['notes']}, {first['provider_attempts']} calls | "
                  f"two-step {second['scored_graph_exact_notes']}/{second['notes']}, {second['provider_attempts']} calls")
            if args.workflow == "compare-hybrid":
                hybrid = reports["luna-stanza"]["scores"][group]
                print(f"{group.upper()} Luna + Stanza {hybrid.get('scored_graph_exact_notes', 0)}/"
                      f"{hybrid.get('notes', 0)}; 0 additional provider calls")
    if args.workflow in ("compare-prompt-order", "compare-entity-typing", "compare-few-shot"):
        variant = {"compare-prompt-order": "reordered", "compare-entity-typing": "typing",
                   "compare-few-shot": "few-shot"}[args.workflow]
        for group in ("en", "es", "all"):
            first = reports["original"]["scores"][group]
            second = reports[variant]["scores"][group]
            print(f"{group.upper()} exact notes and calls | "
                  f"original {first['scored_graph_exact_notes']}/{first['notes']}, {first['provider_attempts']} calls | "
                  f"{variant} {second['scored_graph_exact_notes']}/{second['notes']}, {second['provider_attempts']} calls")


if __name__ == "__main__":
    main()

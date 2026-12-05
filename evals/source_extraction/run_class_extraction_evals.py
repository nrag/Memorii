"""Run the installed production extraction classes directly against labeled notes."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import warnings
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from memorii.core.semantic_ingestion.bootstrap_v3_proposal import (
    normalize_bootstrap_provider_proposal,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_authority import (
    VerifiedBootstrapV3ResourcePolicy,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_dynamic_authority import (
    CurrentBootstrapV3QuoteAuthority,
)
from memorii.core.semantic_ingestion.current_bootstrap_v3_materializer import (
    CurrentBootstrapV3RequestMaterializer,
)
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    LunaProjectAssertionTransport,
)
from memorii.core.semantic_ingestion.luna_semantic_gate import qualify_luna_dispatch
from memorii.core.semantic_ingestion.luna_stanza_profile import (
    DEFAULT_LUNA_MODEL,
    LunaStanzaAssetInventory,
)
from memorii.core.semantic_ingestion.project_assertion_dispatch import (
    ProjectAssertionDispatchRecorder,
)
from memorii.core.semantic_ingestion.project_assertions import (
    ProjectAssertionProviderProposalAdapter,
)
from memorii.core.semantic_ingestion.project_assertions_profile import (
    ProjectAssertionsEgressPolicy,
    load_project_assertions_bundle,
)
from memorii.core.semantic_ingestion.stanza_project_assertions import (
    StanzaProjectAssertionRecovery,
)
from run_extraction_evals import (
    LABELS,
    LABELS_SHA256,
    Edge,
    _diagnostic_matches,
    _proposal_edges,
    _proposal_entities,
    _proposal_event_states,
    _span,
    _summary,
    _typed_matches,
    gold_edges,
    load_labeled_notes,
)

# The current public class consumes a typed admitted request. The frozen fixture
# constructs it without creating a Hermes runtime, storage, or network authority.
from tests.fixtures.semantic_ingestion.source_normalization_fixture_builder import (
    build_bootstrap_freeform_prepared_source,
)


def evaluate(
    *, mode: str, assets: Path, output: Path, limit: int | None, key: str | None,
    model: str = DEFAULT_LUNA_MODEL, dataset: Path | None = None, dataset_sha256: str | None = None,
) -> dict:
    notes, corpus_digest = load_labeled_notes(
        dataset=dataset, dataset_sha256=dataset_sha256, default_labels=LABELS, default_sha256=LABELS_SHA256,
    )
    total_notes = len(notes)
    if limit is not None:
        if limit < 1:
            raise ValueError("limit must be positive")
        notes = notes[:limit]
    if mode == "live" and not key:
        raise ValueError("A live Luna key is required")
    bundle = load_project_assertions_bundle()
    policy = VerifiedBootstrapV3ResourcePolicy.from_bundle(bundle).for_extraction_model(
        model, release_sha256=sha256(("extraction-evaluation:" + model).encode()).hexdigest(),
    )
    materializer = CurrentBootstrapV3RequestMaterializer(resource_policy=policy)
    quotes = CurrentBootstrapV3QuoteAuthority()
    adapter = ProjectAssertionProviderProposalAdapter(
        semantic_contract_digest=policy.catalog_digest, resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
    )
    stanza = StanzaProjectAssertionRecovery.from_manifest(
        adapter=adapter, manifest=LunaStanzaAssetInventory.pinned().analyzer_manifest(), asset_root=assets,
    )
    egress = ProjectAssertionsEgressPolicy()
    rows = []
    for note in notes:
        started = time.perf_counter()
        expected = gold_edges(note)
        predicted = set()
        unscored_literal_edges: list[dict] = []
        unscored_operations: list[dict] = []
        predicted_entities = set()
        predicted_event_states = set()
        attempt_count = 0
        attempt_diagnostics = []
        failure = None
        outcome = "unsupported_language" if note.language not in stanza.supported_languages else "unavailable"
        if outcome != "unsupported_language":
            source = build_bootstrap_freeform_prepared_source(
                source_id=note.id, source_text=note.text, source_digest=sha256(note.text.encode("utf-8")).hexdigest(),
            )
            material = materializer.materialize(source=source)
            request, = material.runtime_authority.proposal_requests
            quotes.register(material)
            recorder = ProjectAssertionDispatchRecorder()
            if mode == "live":
                def is_authorized(candidate, admitted=request):
                    return candidate == admitted and egress.permits(
                        direct_user_authored=candidate.segment.message_admission_identity is not None,
                        installation_scope_authorized=True, segment_text=candidate.segment.segment_text,
                    )

                transport = LunaProjectAssertionTransport(
                    adapter=adapter,
                    egress_authorized=is_authorized,
                    credential_resolver=lambda: key,
                    model=model,
                    dispatches=recorder,
                )
                result = qualify_luna_dispatch(
                    request=request, result=transport.dispatch_once(request, permit=lambda: True),
                    stanza=stanza, analyzer_manifest_digest=stanza.analyzer_manifest_digest,
                    is_authorized=is_authorized, resolve_quote=quotes.resolve,
                )
                attempts = recorder.attempts()
                attempt_count = len(attempts)
                attempt_diagnostics = [
                    {
                        "ordinal": attempt.ordinal,
                        "outcome": attempt.outcome,
                        "provider_status": attempt.provider_status.value,
                        "semantic_validation": attempt.semantic_validation,
                        "failure_code": attempt.failure_code.value if attempt.failure_code else None,
                        "actual_model": attempt.actual_model,
                    }
                    for attempt in attempts
                ]
                outcome = result.outcome
                proposal = result.proposal
            else:
                result = stanza.recover(request)
                outcome = "stanza" if result is not None else "withheld"
                proposal = result.proposal if result is not None else None
            if proposal is not None:
                try:
                    normalized = normalize_bootstrap_provider_proposal(
                        provider=proposal, request=request, originating_attempt_digest="0" * 64,
                        resolve_quote=quotes.resolve, projection_quote_verifier=quotes,
                        payload_limit_authority=material.runtime_authority.payload_limit_authority,
                    )
                    payload = SimpleNamespace(normalized_proposals=(normalized,))
                    predicted = _proposal_edges(
                        payload, unscored_literals=unscored_literal_edges, unscored_operations=unscored_operations,
                    )
                    predicted_entities = _proposal_entities(payload)
                    predicted_event_states = _proposal_event_states(payload)
                except ValueError as error:
                    failure = f"{type(error).__name__}: {error}"
                    outcome = "normalization_rejected"
        endpoint_matches, citation_matches = _diagnostic_matches(predicted, expected)
        typed_edges, typed_citations = _typed_matches(predicted, predicted_entities, note)
        expected_event_states = {
            (entity.mention, entity.state)
            for entity in note.expected.entities if entity.state is not None
        }
        row = {
            "id": note.id, "language": note.language, "origin": outcome,
            "provider_attempts": attempt_count, "expected_edges": len(expected),
            "attempt_diagnostics": attempt_diagnostics,
            "expected_entities": len(note.expected.entities),
            "matched_entities": len(predicted_entities & {(entity.type, entity.mention) for entity in note.expected.entities}),
            "expected_event_states": len(expected_event_states),
            "matched_event_states": len(predicted_event_states & expected_event_states),
            "proposed_event_states": [
                {"mention": span.model_dump(mode="json"), "state": state}
                for span, state in sorted(predicted_event_states, key=lambda value: (value[0].start, value[1]))
            ],
            "proposed_entities": [
                {"type": kind, "mention": span.model_dump(mode="json")}
                for kind, span in sorted(predicted_entities, key=lambda value: (value[1].start, value[0]))
            ],
            "matched_directed_edges": len({edge.direction() for edge in predicted} & {
                edge.direction() for edge in expected
            }),
            "matched_exact_citations": len(predicted & expected),
            "matched_typed_edges": typed_edges, "matched_typed_citations": typed_citations,
            "endpoint_containment_matches": endpoint_matches,
            "independent_exact_citation_matches": citation_matches,
            "proposed_edges": [edge.model_dump(mode="json") for edge in sorted(
                predicted, key=lambda edge: (edge.predicate, edge.subject.start, edge.object.start)
            )],
            "unscored_literal_edges": unscored_literal_edges,
            "unscored_operations": unscored_operations,
            "new_committed_claims": 0, "elapsed_seconds": time.perf_counter() - started,
            "failure": failure,
        }
        rows.append(row)
        summary = _summary(rows)
        for group in (summary["all"], *summary["by_language"].values()):
            group.pop("committed_claims")
        report = {
            "level": "class", "mode": mode, "complete": len(rows) == total_notes,
            "selected_cases_completed": len(rows) == len(notes), "corpus_sha256": corpus_digest,
            "model": model, "writer_attached": False,
            "request_fixture": "English-only admitted language route; unsupported languages are not sent to the provider.",
            "live_provider_calls": sum(row["provider_attempts"] for row in rows) if mode == "live" else 0,
            "summary": summary, "cases": rows,
        }
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"{len(rows)}/{len(notes)} {note.id}: {outcome}", flush=True)
    return report


def evaluate_open_candidates(*, assets, output, limit, detector, extractor, dataset=None, dataset_sha256=None):
    """Measure unverified Stanza candidates; dataset language is used only in reporting."""
    from memorii.core.semantic_ingestion.source_preparation import (
        BootstrapTextPreparationProducer,
    )

    notes, corpus_digest = load_labeled_notes(
        dataset=dataset, dataset_sha256=dataset_sha256, default_labels=LABELS, default_sha256=LABELS_SHA256,
    )
    total = len(notes)
    if limit is not None:
        notes = notes[:limit]
    rows = []
    for note in notes:
        started = time.perf_counter()
        predicted, entities, decisions = set(), set(), []
        for start, end in BootstrapTextPreparationProducer._safe_ranges(note.text, 4096):
            text = note.text[start:end]
            result = extractor.extract_detected(text=text, detector=detector)
            decisions.append({
                "start": start, "end": end, "status": result.decision.status,
                "language": result.decision.language, "source_digest": result.decision.source_digest,
                "model_fingerprint": result.decision.model_fingerprint,
                "candidates": [item.model_dump(mode="json") for item in result.decision.candidates],
                "diagnostics": [vars(item) for item in result.candidate.diagnostics] if result.candidate else [],
            })
            if result.candidate is None:
                continue
            proposal = result.candidate.proposal
            spans = {}
            for mention in proposal.mentions:
                context = mention.mention_context_quote
                if context is None or text.count(context) != 1 or context.count(mention.mention_quote) != 1:
                    raise ValueError("candidate mention is not uniquely bound to its source")
                offset = start + text.index(context) + context.index(mention.mention_quote)
                span = _span(mention.mention_quote, offset, offset + len(mention.mention_quote))
                spans[mention.local_id] = span
                entities.add((mention.proposed_type or "untyped", span))
            for fact in proposal.facts:
                if text.count(fact.assertion_quote) != 1:
                    raise ValueError("candidate assertion is not uniquely bound to its source")
                offset = start + text.index(fact.assertion_quote)
                predicted.add(Edge(
                    predicate=fact.predicate_id, subject=spans[fact.subject_entity_ref],
                    object=spans[fact.object.entity_ref],
                    citation=_span(fact.assertion_quote, offset, offset + len(fact.assertion_quote)),
                    polarity=fact.polarity, commitment=fact.commitment,
                ))
        expected = gold_edges(note)
        statuses = {decision["status"] for decision in decisions}
        if predicted or entities:
            outcome = "candidates" if statuses == {"selected"} else "partial_candidates"
        elif statuses == {"selected"}:
            outcome = "no_candidate"
        elif statuses == {"uncertain"}:
            outcome = "uncertain"
        elif statuses == {"unsupported"}:
            outcome = "unsupported"
        else:
            outcome = "partial_no_candidate" if "selected" in statuses else "unavailable"
        endpoint_matches, citation_matches = _diagnostic_matches(predicted, expected)
        typed_edges, typed_citations = _typed_matches(predicted, entities, note)
        expected_states = {(entity.mention, entity.state) for entity in note.expected.entities if entity.state is not None}
        row = {
            "id": note.id, "language": note.language, "origin": outcome,
            "provider_attempts": 0, "expected_edges": len(expected), "expected_entities": len(note.expected.entities),
            "matched_entities": len(entities & {(entity.type, entity.mention) for entity in note.expected.entities}),
            "expected_event_states": len(expected_states), "matched_event_states": 0, "proposed_event_states": [],
            "proposed_entities": [{"type": kind, "mention": span.model_dump(mode="json")}
                                  for kind, span in sorted(entities, key=lambda value: (value[1].start, value[0]))],
            "matched_directed_edges": len({edge.direction() for edge in predicted} & {edge.direction() for edge in expected}),
            "matched_exact_citations": len(predicted & expected), "matched_typed_edges": typed_edges,
            "matched_typed_citations": typed_citations, "endpoint_containment_matches": endpoint_matches,
            "independent_exact_citation_matches": citation_matches,
            "proposed_edges": [edge.model_dump(mode="json") for edge in sorted(
                predicted, key=lambda edge: (edge.predicate, edge.subject.start, edge.object.start))],
            "unscored_literal_edges": [], "unscored_operations": [], "new_committed_claims": 0,
            "elapsed_seconds": time.perf_counter() - started, "source_language_decisions": decisions,
        }
        rows.append(row)
        summary = _summary(rows)
        for group in (summary["all"], *summary["by_language"].values()):
            group.pop("committed_claims")
        report = {"level": "class", "mode": "open-candidate", "complete": len(rows) == total,
                  "selected_cases_completed": len(rows) == len(notes), "corpus_sha256": corpus_digest,
                  "scope": "Unverified Stanza candidates; no Hermes, semantic qualification, or graph writes.",
                  "language_source": "source text, independently of dataset labels", "writer_attached": False,
                  "live_provider_calls": 0, "summary": summary, "cases": rows}
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"{len(rows)}/{len(notes)} {note.id}: {outcome}", flush=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("live", "fallback", "open-candidate"))
    parser.add_argument("--assets", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--limit", type=int, help="Run an initial subset for debugging")
    parser.add_argument("--model", default=os.environ.get("MEMORII_EXTRACTION_MODEL", DEFAULT_LUNA_MODEL))
    parser.add_argument("--dataset", type=Path, help="Alternate labeled JSONL dataset")
    parser.add_argument("--dataset-sha256", help="Required SHA-256 of an alternate dataset")
    parser.add_argument("--language-model", type=Path)
    parser.add_argument("--language-model-sha256")
    parser.add_argument("--language-packs", type=Path)
    parser.add_argument("--language-min-probability-ppm", type=int)
    parser.add_argument("--language-min-margin-ppm", type=int)
    parser.add_argument("--open-profile-config", type=Path, help="Configured V2 detector and paired analyzer inventories")
    parser.add_argument("--nominal-config", type=Path, help="Explicitly enroll the experimental nominal capability")
    parser.add_argument("--event-state-config", type=Path, help="Explicitly select source-event language packs")
    parser.add_argument("--event-facts", action="store_true", help="Select event/participant graph facts")
    parser.add_argument("--source-mentions", action="store_true", help="Explicitly select source-bound named mentions")
    parser.add_argument("--research-ner-label-map", type=Path,
                        help="Class-only research mapping of corroborated analyzer tags; requires --source-mentions")
    parser.add_argument("--source-syntax-config", type=Path, help="Explicitly select source syntax language packs")
    parser.add_argument("--source-clause-config", type=Path, help="Explicitly select experimental coordinated-clause language packs")
    parser.add_argument("--source-literal-dates", action="store_true", help="Select the experimental exact ISO date path")
    parser.add_argument("--source-literal-date-config", type=Path, help="Explicit V2 source date language packs")
    parser.add_argument("--source-nominal-date-config", type=Path, help="Explicit noun/date language packs")
    parser.add_argument("--sentence-assets", type=Path, help="Local sentence model and tokenizer directories")
    parser.add_argument("--sentence-policy", type=Path, help="Explicit model sentence thresholds and limits JSON")
    parser.add_argument("--project-profile", action="store_true", help="Explicitly select the legacy project profile")
    args = parser.parse_args()
    if args.research_ner_label_map is not None and not args.source_mentions:
        parser.error("--research-ner-label-map requires --source-mentions")
    if args.research_ner_label_map is not None and (args.open_profile_config is None or args.mode != "fallback"):
        parser.error("--research-ner-label-map requires the open graph fallback path")
    if args.nominal_config is not None and (args.open_profile_config is None or args.mode == "open-candidate"):
        parser.error("--nominal-config requires the open graph profile")
    if args.event_state_config is not None and (args.open_profile_config is None or args.mode == "open-candidate"):
        parser.error("--event-state-config requires the open graph profile")
    if args.event_facts and args.event_state_config is None:
        parser.error("--event-facts requires --event-state-config")
    if args.source_mentions and (args.open_profile_config is None or args.mode == "open-candidate"):
        parser.error("--source-mentions requires the open graph profile")
    if args.source_clause_config is not None and (args.open_profile_config is None or args.mode == "open-candidate"):
        parser.error("--source-clause-config requires the open graph profile")
    if args.source_syntax_config is not None and (args.open_profile_config is None
            or args.mode == "open-candidate" or not args.source_mentions):
        parser.error("--source-syntax-config requires the open graph profile and --source-mentions")
    if args.source_literal_dates != (args.source_literal_date_config is not None) or (args.source_literal_dates and (args.open_profile_config is None or args.mode == "open-candidate")):
        parser.error("--source-literal-dates requires the open graph profile and --source-literal-date-config")
    if args.source_nominal_date_config is not None and not args.source_literal_dates:
        parser.error("--source-nominal-date-config requires --source-literal-dates")
    if args.limit is not None and args.limit < 1:
        parser.error("limit must be positive")
    if (args.dataset is None) != (args.dataset_sha256 is None):
        parser.error("dataset and dataset-sha256 must be supplied together")
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("output must be a new file in an existing directory")
    if args.mode != "open-candidate" and args.project_profile == (args.open_profile_config is not None):
        parser.error("supply --open-profile-config for V2, or explicitly select --project-profile")
    if (args.sentence_assets is None) != (args.sentence_policy is None) or (
        args.sentence_assets is not None and (args.open_profile_config is None or args.mode == "open-candidate")
    ):
        parser.error("sentence assets and policy must be supplied together with the open profile")
    if args.mode == "open-candidate":
        if args.project_profile or args.open_profile_config is not None:
            parser.error("open-candidate does not select a production profile")
        if any(value is None for value in (args.language_model, args.language_model_sha256, args.language_packs,
                                            args.language_min_probability_ppm, args.language_min_margin_ppm)):
            parser.error("open-candidate requires the language model, digest, packs, and explicit thresholds")
        from memorii.core.semantic_ingestion.open_luna_stanza_profile import (
            OpenGraphStanzaPack,
            OpenGraphStructurePolicy,
        )
        from memorii.core.semantic_ingestion.source_language_detection import (
            FastTextSourceLanguageDetector,
        )
        from memorii.core.semantic_ingestion.stanza_source_proposals import (
            StanzaSourcePack,
            StanzaSourceProposalExtractor,
        )

        detector = FastTextSourceLanguageDetector.from_local_model(
            model_path=args.language_model, model_sha256=args.language_model_sha256, expected_fasttext_version="0.9.2",
            minimum_probability_ppm=args.language_min_probability_ppm, minimum_margin_ppm=args.language_min_margin_ppm,
        )
        entries = json.loads(args.language_packs.read_text())
        if not isinstance(entries, list) or any(not isinstance(item, dict) or set(item) != {"pack", "structure"}
                                                for item in entries):
            parser.error("each language pack must contain explicit pack and structure objects")
        packs = [(OpenGraphStanzaPack.model_validate(item["pack"]), OpenGraphStructurePolicy.model_validate(item["structure"]))
                 for item in entries]
        if not packs or len({pack.language for pack, _ in packs}) != len(packs):
            parser.error("language packs must contain unique languages")
        extractor = StanzaSourceProposalExtractor.from_packs({
            pack.language: StanzaSourcePack(manifest=pack.manifest(), asset_root=args.assets,
                                            structure_policy=structure.policy()) for pack, structure in packs
        })
        report = evaluate_open_candidates(assets=args.assets, output=args.output, limit=args.limit, detector=detector,
                                          extractor=extractor, dataset=args.dataset, dataset_sha256=args.dataset_sha256)
        print(json.dumps(report["summary"], indent=2))
        return
    key = None
    if args.mode == "live":
        if not sys.stdin.isatty():
            parser.error("live mode requires a Terminal for hidden API key input")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                key = getpass.getpass("OpenAI API key (input hidden): ").strip()
            except (getpass.GetPassWarning, EOFError):
                parser.error("hidden key entry is unavailable")
        if not key:
            parser.error("an API key is required")
    if args.open_profile_config is not None:
        from open_class_evals import evaluate_open_class

        report = evaluate_open_class(mode=args.mode, assets=args.assets, config=args.open_profile_config,
                                     output=args.output, limit=args.limit, key=key, model=args.model,
                                     dataset=args.dataset, dataset_sha256=args.dataset_sha256,
                                     sentence_assets=args.sentence_assets, sentence_policy=args.sentence_policy,
                                     nominal_config=args.nominal_config, event_state_config=args.event_state_config,
                                     event_facts=args.event_facts,
                                     research_ner_label_map=args.research_ner_label_map,
                                     source_mentions=args.source_mentions, source_syntax_config=args.source_syntax_config,
                                     source_clause_config=args.source_clause_config,
                                     source_literal_dates=args.source_literal_dates, source_literal_date_config=args.source_literal_date_config,
                                     source_nominal_date_config=args.source_nominal_date_config)
    else:
        report = evaluate(mode=args.mode, assets=args.assets, output=args.output, limit=args.limit, key=key,
                          model=args.model, dataset=args.dataset, dataset_sha256=args.dataset_sha256)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()

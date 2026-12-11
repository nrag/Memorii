"""Class-level evaluation of the new Luna-first/Stanza candidate runtime.

This does not exercise Hermes, persistence, or semantic graph promotion.
The fallback mode uses three controlled failed dispatches and no network.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from memorii.core.semantic_ingestion.contracts import ProviderEntityObject
from memorii.core.semantic_ingestion.luna_project_assertion_transport import (
    ProjectAssertionDispatchResult,
)
from memorii.core.semantic_ingestion.luna_recovery_dispatch import (
    is_luna_recovery_dispatch_transition,
)
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.source_language_detection import (
    FastTextSourceLanguageDetector,
)
from memorii.core.semantic_ingestion.stanza_candidate_extraction import (
    StanzaCandidateExtractor,
    StanzaCandidatePack,
)
from memorii.core.semantic_ingestion.stanza_only_luna_transport import (
    StanzaOnlyLunaTransport,
)
from memorii.core.semantic_ingestion.stanza_only_runtime import (
    StanzaOnlyRequestV1,
    StanzaOnlyRuntime,
)

CORPUS_SHA256 = "37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5"
CHALLENGE_SHA256 = "1cdfc510105b59e87f02f461a0c4ed375516075a499aa94e054ebc07a9fff9a7"
WORKFLOW_COMPARISON_SHA256 = "b7924c1889079e6d56c5efe1e7a88f25d45fd7c6da29589b1d4a817b7f87155d"
STAGE_ISOLATION_SHA256 = "eb3c548ad8f90e9dcf60e4b3a1d31340d96a38750f8bfd606550bb4e9413b1fd"
ENTITY_TYPING_SHA256 = "fbd792ab4438d33edffff05d0e0edd78a631e92d0f74ce3644ea4064127de3cd"
FEW_SHOT_HOLDOUT_SHA256 = "2de932960031c9c0f3d6adfa6456af80135ec49a264b3782ab4a82b2a02fc6c1"
PROMPT_QUALITY_HOLDOUT_SHA256 = "0170535d77f44e6d4f14eaf5214c98cc77cdab652efb1bc7d810ffe54207cd95"
RELATIONSHIP_CLOSURE_HOLDOUT_SHA256 = "ff1e77bf255157aadc874f8fdbdb1ae5c5f89761ee9fbbcbb2831311338fad2f"
COORDINATED_EXTRACTION_HOLDOUT_SHA256 = "c62b4aafe9307293ca882d14f385a3575ae753f55d645c01728f11fda1493002"
ASSIGNMENT_TYPING_VALIDATION_SHA256 = "94622c64b473e54750fc0057d541ce112cd3a3deb6d725b5419a9f1c7ea1a9df"
PLANNED_ASSIGNMENT_VALIDATION_SHA256 = "84fb4d2fc590a8df787dedfee1a2bf8e49a373c59e712bc1b53e5f52c43c4361"
ENGLISH_ASSIGNMENT_VALIDATION_SHA256 = "3de314032beae3ae4640ba3bc4ff7192a6ef6f96ffc02d19b78c0d02a41776ab"
STANDING_STANZA_VALIDATION_SHA256 = "e080374ee54619391f11d91e71dfb2913d8a5fbda1504d7c04246565578e7466"
STANDING_TEMPORAL_VALIDATION_SHA256 = "e903c1a236328e792a129eb81c7102c01afb331fc25ce57a896170e8440c1720"
UNCERTAIN_EVENT_VALIDATION_SHA256 = "50d50668dd60a8ba06f7572a73a9101d86fcb96b221c65ce839b1ced05f7eaea"
PLANNED_TARGET_SMOKE_SHA256 = "f069d992de5e7d885b44122ef353cf54b253fed65e3a7ad344dbdd03dd14e0e5"
STANDING_STANZA_VALIDATION_DIGESTS = frozenset({STANDING_STANZA_VALIDATION_SHA256, STANDING_TEMPORAL_VALIDATION_SHA256})
EVENT_INTEGRITY_EVAL_SPLITS = {
    "7d4a9ac5a3396ee407d5f6b98c444030c2f040a169507d1b7b500c55eb8ba1ad": "validation",
    "6c66539836a7bfb1f5563cc5e6b8b43ef0305e00124bd56fdcff1847dbc4f895": "test",
}
CORPUS_SIZES = {
    CORPUS_SHA256: 50,
    CHALLENGE_SHA256: 16,
    WORKFLOW_COMPARISON_SHA256: 16,
    STAGE_ISOLATION_SHA256: 12,
    ENTITY_TYPING_SHA256: 16,
    FEW_SHOT_HOLDOUT_SHA256: 16,
    PROMPT_QUALITY_HOLDOUT_SHA256: 16,
    RELATIONSHIP_CLOSURE_HOLDOUT_SHA256: 16,
    COORDINATED_EXTRACTION_HOLDOUT_SHA256: 16,
    ASSIGNMENT_TYPING_VALIDATION_SHA256: 16,
    PLANNED_ASSIGNMENT_VALIDATION_SHA256: 16,
    ENGLISH_ASSIGNMENT_VALIDATION_SHA256: 16,
    UNCERTAIN_EVENT_VALIDATION_SHA256: 16,
    PLANNED_TARGET_SMOKE_SHA256: 4,
    **dict.fromkeys(STANDING_STANZA_VALIDATION_DIGESTS, 16),
    **dict.fromkeys(EVENT_INTEGRITY_EVAL_SPLITS, 16),
}


def load_corpus(path):
    """Load only a frozen, explicitly versioned evaluation corpus."""
    data = path.read_bytes()
    digest = sha256(data).hexdigest()
    expected_size = CORPUS_SIZES.get(digest)
    if expected_size is None:
        raise ValueError("the extraction corpus does not match a known version")
    notes = [json.loads(line) for line in data.splitlines() if line.strip()]
    if len(notes) != expected_size or len({note["id"] for note in notes}) != expected_size:
        raise ValueError("the extraction corpus has an invalid number of unique notes")
    if digest == UNCERTAIN_EVENT_VALIDATION_SHA256 and Counter(note["language"] for note in notes) != {"en": 8, "es": 8}:
        raise ValueError("uncertain-event validation requires eight notes per language")
    return notes, digest


class ClassJournal:
    """One in-memory journal per note; this does not test durable storage."""

    def __init__(self) -> None:
        self.value = None

    def read(self):
        return True, self.value

    def advance(self, *, expected, updated):
        if self.value != expected or not is_luna_recovery_dispatch_transition(expected, updated):
            return False
        self.value = updated
        return True


def controlled_failure(_request, *, source_text, permit):
    del source_text
    if not permit():
        return ProjectAssertionDispatchResult("denied", dispatched=False)
    return ProjectAssertionDispatchResult("retryable_failure", dispatched=True)


@dataclass(frozen=True)
class ScoredGraph:
    entities: set[tuple[str, int, int]]
    edges: set[tuple[str, int, int, int, int, str, str, int | None, int | None, int, int]]
    states: set[tuple[int, int, str]]
    unscored_members: int = 0


def labeled_graph(graph):
    """Read the labeled graph shape also used by the saved prototype output."""
    entities = {item["id"]: item for item in graph["entities"]}
    expected_entities = {(item["type"].casefold(), item["mention"]["start"], item["mention"]["end"])
                         for item in entities.values()}
    expected_states = {(item["mention"]["start"], item["mention"]["end"], item["state"].casefold())
                       for item in entities.values() if item.get("state")}
    def attribution(edge):
        identifier = edge.get("attributed_to_id")
        mention = entities[identifier]["mention"] if identifier else None
        return (mention["start"], mention["end"]) if mention else (None, None)

    expected_edges = {(edge["predicate"].casefold(), entities[edge["subject_id"]]["mention"]["start"],
                       entities[edge["subject_id"]]["mention"]["end"],
                       entities[edge["object_id"]]["mention"]["start"],
                       entities[edge["object_id"]]["mention"]["end"],
                       edge.get("polarity", "positive"), edge.get("commitment", "asserted"), *attribution(edge),
                       edge["evidence"]["start"], edge["evidence"]["end"])
                      for edge in graph["relationships"]}
    return ScoredGraph(expected_entities, expected_edges, expected_states)


def candidate_graph(candidate):
    actual_entities, actual_edges, actual_states = set(), set(), set()
    unscored_members = 0
    if candidate is not None:
        unscored_members += (len(candidate.proposal.corrections) + len(candidate.proposal.retractions)
                             + len(candidate.proposal.identity_operations))
        quotes = {(item.member_id, item.field): item for item in candidate.quotes}
        spans = {}
        for mention in candidate.proposal.mentions:
            quote = quotes.get((mention.local_id, "mention"))
            if quote is not None:
                spans[mention.local_id] = (quote.start, quote.end)
                if mention.proposed_type:
                    actual_entities.add((mention.proposed_type.casefold(), quote.start, quote.end))
                else:
                    unscored_members += 1
            else:
                unscored_members += 1
        for fact in candidate.proposal.facts:
            citation = quotes.get((fact.local_id, f"{fact.local_id}.assertion"))
            attributed = spans.get(fact.attributed_to_entity_ref) if fact.attributed_to_entity_ref else (None, None)
            if (isinstance(fact.object, ProviderEntityObject) and citation is not None and attributed is not None
                    and fact.subject_entity_ref in spans and fact.object.entity_ref in spans):
                actual_edges.add((fact.predicate_id.casefold(), *spans[fact.subject_entity_ref],
                                  *spans[fact.object.entity_ref], fact.polarity, fact.commitment,
                                  *attributed, citation.start, citation.end))
            else:
                unscored_members += 1
        for state in candidate.proposal.action_states:
            action = quotes.get((state.local_id, "action"))
            if action is not None:
                actual_states.add((action.start, action.end, state.state_id.casefold()))
            else:
                unscored_members += 1
    return ScoredGraph(actual_entities, actual_edges, actual_states, unscored_members)


def score_graphs(expected: ScoredGraph, actual: ScoredGraph):
    """Compare exact source spans, labels, direction and citations without label maps."""
    expected_directed = {edge[:9] for edge in expected.edges}
    actual_directed = {edge[:9] for edge in actual.edges}
    expected_endpoints = {edge[1:9] for edge in expected.edges}
    actual_endpoints = {edge[1:9] for edge in actual.edges}
    covering_citations = sum(any(
        prediction[:9] == reference[:9] and prediction[9] <= reference[9] and prediction[10] >= reference[10]
        for prediction in actual.edges) for reference in expected.edges)
    return {
        "expected_entities": len(expected.entities), "proposed_entities": len(actual.entities),
        "matched_entities": len(expected.entities & actual.entities),
        "expected_edges": len(expected.edges), "proposed_edges": len(actual.edges),
        "matched_directed_edges": len(expected_directed & actual_directed),
        "matched_directed_endpoints": len(expected_endpoints & actual_endpoints),
        "matched_exact_citations": len(expected.edges & actual.edges),
        "matched_covering_citations": covering_citations,
        "expected_event_states": len(expected.states), "proposed_event_states": len(actual.states),
        "matched_event_states": len(expected.states & actual.states),
        "unscored_members": actual.unscored_members,
    }


def graph_scores(note, candidate):
    return score_graphs(labeled_graph(note["expected"]), candidate_graph(candidate))


def scored_graph_exact(counts):
    """Require both recall and precision for every currently scored graph field."""
    return counts["unscored_members"] == 0 and all(counts[expected] == counts[proposed] == counts[matched] for expected, proposed, matched in (
        ("expected_entities", "proposed_entities", "matched_entities"),
        ("expected_edges", "proposed_edges", "matched_exact_citations"),
        ("expected_event_states", "proposed_event_states", "matched_event_states"),
    ))



def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("live", "fallback"), required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--model", default=os.environ.get("MEMORII_EXTRACTION_MODEL", "gpt-6-luna"))
    args = parser.parse_args()
    if args.mode == "live" and not os.environ.get("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY is required for live mode")
    notes, corpus_digest = load_corpus(args.corpus)
    if corpus_digest == UNCERTAIN_EVENT_VALIDATION_SHA256:
        parser.error("the uncertain-event validation corpus requires the direct comparison workflow")
    config_bytes = args.config.read_bytes()
    config = json.loads(config_bytes)
    packs = tuple(OpenGraphStanzaPack.model_validate(item) for item in config["stanza_packs"])
    pack_by_language = {pack.language: pack for pack in packs}
    if len(pack_by_language) != len(packs):
        raise ValueError("Stanza language packs must be unique")
    extractor = StanzaCandidateExtractor.from_packs({pack.language: StanzaCandidatePack(
        manifest=pack.manifest(), asset_root=args.assets) for pack in packs})
    detector = FastTextSourceLanguageDetector.from_local_model(
        model_path=args.assets / config["language_model"]["relative_path"],
        model_sha256=config["language_model"]["sha256"],
        expected_fasttext_version=config["language_runtime_version"],
        minimum_probability_ppm=config["minimum_probability_ppm"],
        minimum_margin_ppm=config["minimum_margin_ppm"],
    )
    selection_digest = sha256(config_bytes + b"\0" + args.model.encode("utf-8")).hexdigest()
    manifests = {pack.language: (pack.manifest().contract().manifest_digest,
                                 pack.manifest().contract().analyzer_fingerprint) for pack in packs}
    def authorized(request):
        return request.selection_digest == selection_digest
    dispatch = (controlled_failure if args.mode == "fallback" else StanzaOnlyLunaTransport(
        model=args.model, is_authorized=authorized, credential_resolver=lambda: os.environ.get("OPENAI_API_KEY")))
    runtime = StanzaOnlyRuntime(extractor=extractor, manifests=manifests, selection_digest=selection_digest,
                                is_authorized=authorized, dispatch=dispatch)
    if args.limit is not None and not 1 <= args.limit <= len(notes):
        raise ValueError("the extraction corpus or note limit is invalid")
    selected_notes = notes if args.limit is None else notes[:args.limit]
    if args.output.exists():
        raise ValueError("output already exists")
    totals: dict[str, Counter] = {"all": Counter(), "en": Counter(), "es": Counter()}
    rows = []
    for note in selected_notes:
        text = note["text"]
        decision = detector.detect(text, available_languages=tuple(pack_by_language))
        source_digest = sha256(text.encode("utf-8")).hexdigest()
        request = StanzaOnlyRequestV1.for_source(source_id=note["id"], source_digest=source_digest,
            source_text=text, language=decision.language or "und", selection_digest=selection_digest)
        result = runtime.extract(request=request, source_text=text, journal=ClassJournal())
        candidate = result.candidate if result is not None else None
        counts = graph_scores(note, candidate)
        graph_exact = candidate is not None and scored_graph_exact(counts)
        outcome = result.origin if result is not None else "unavailable"
        attempts = result.attempts_lower_bound if result is not None else 0
        attempts_upper = result.attempts_upper_bound if result is not None else 0
        actual_attempts = attempts if args.mode == "live" else 0
        actual_attempts_upper = attempts_upper if args.mode == "live" else 0
        controlled_attempts = attempts if args.mode == "fallback" else 0
        for key in ("all", note["language"]):
            totals[key].update(counts)
            totals[key]["notes"] += 1
            totals[key]["scored_graph_exact_notes"] += int(graph_exact)
            totals[key]["provider_attempts_lower_bound"] += actual_attempts
            totals[key]["provider_attempts_upper_bound"] += actual_attempts_upper
            totals[key]["controlled_failed_dispatches"] += controlled_attempts
            totals[key][f"outcome_{outcome}"] += 1
        rows.append({"id": note["id"], "language": note["language"], "detection_status": decision.status,
                     "detected_language": decision.language,
                     "outcome": outcome, "provider_attempts_lower_bound": actual_attempts,
                     "provider_attempts_upper_bound": actual_attempts_upper,
                     "controlled_failed_dispatches": controlled_attempts,
                     "candidate": candidate.model_dump(mode="json") if candidate else None,
                     "scored_graph_exact": graph_exact, **counts})
        print(f"{len(rows)}/{len(selected_notes)} {note['id']}: {outcome}, {counts['matched_directed_edges']}/{counts['expected_edges']} edges",
              flush=True)
    args.output.write_text(json.dumps({"mode": args.mode, "evaluation": "unverified_candidate_class",
        "corpus_sha256": corpus_digest, "complete": len(rows) == len(notes),
        "model": args.model if args.mode == "live" else None,
        "scores": {key: dict(value) for key, value in totals.items()}, "cases": rows,
        "limitations": ["not Hermes", "no durable persistence", "no semantic graph publication",
                        "literal-valued edges, corrections and retractions are not scored",
                        "directed endpoint matches do not establish predicate meaning",
                        "covering citation matches are a diagnostic, not exact matches",
                        "labels require exact matches"]}, indent=2) + "\n")


if __name__ == "__main__":
    main()

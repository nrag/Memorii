"""Rescore a versioned label correction and compare a Stanza schedule guard offline."""

from __future__ import annotations

import argparse
import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from luna_prompt_quality import STANDING_ONE_CALL_WORKFLOW, UNCERTAIN_EVENT_WORKFLOW
from luna_stanza_citation_replay import (
    STANDING_TEMPORAL_BASELINE_PROFILE,
    STANDING_TEMPORAL_REPAIRS,
    _load,
    _load_comparison,
)
from luna_stanza_hybrid import create_analyzer, replay
from memorii.core.semantic_ingestion.stanza_only_candidate import StanzaOnlyCandidateV1
from run_stanza_schedule_ab import (
    COMBINED,
    STANDING_TEMPORAL_CORPUS,
    _verify_control,
    _write,
)
from stanza_runtime_class_evals import candidate_graph, labeled_graph, load_corpus

_LABEL_ROOT = Path(__file__).parent
_ORIGINAL_LABELS = _LABEL_ROOT / "uncertain-event-validation-v1" / "labels.jsonl"
_CORRECTED_LABELS = _LABEL_ROOT / "uncertain-event-validation-v2" / "labels.jsonl"
_CORRECTED_SHA256 = "16a59b05fa2172b0860dd56d9c2dd02633298377c3d8c8941e741307703de097"
_REPLAY_OPTIONS = {"normalize_articles": True, "trim_scope": True, "trim_punctuation": True,
                   "repair_stitched": False, **COMBINED, **STANDING_TEMPORAL_REPAIRS}


def _load_corrected_labels():
    original = _ORIGINAL_LABELS.read_bytes()
    corrected = _CORRECTED_LABELS.read_bytes()
    digest = sha256(corrected).hexdigest()
    if (digest != _CORRECTED_SHA256 or original.count(b'"type":"date"') != 20
            or corrected != original.replace(b'"type":"date"', b'"type":"time_expression"')):
        raise ValueError("the audited validation version must change only the 20 calendar entity types")
    return [json.loads(line) for line in corrected.splitlines()], digest


def _graph_delta(note, control, variant):
    before_candidate, after_candidate = (
        StanzaOnlyCandidateV1.model_validate_json(json.dumps(row["candidate"])) if row["candidate"] else None
        for row in (control, variant)
    )
    before, after = candidate_graph(before_candidate), candidate_graph(after_candidate)

    def other_quotes(candidate):
        if candidate is None:
            return ()
        schedule_assertions = {f"{fact.local_id}.assertion" for fact in candidate.proposal.facts
                               if fact.predicate_id == "scheduled_for"}
        return tuple(quote for quote in candidate.quotes if quote.field not in schedule_assertions)

    def non_schedule_edges(graph):
        return {edge for edge in graph.edges if edge[0] != "scheduled_for"}

    def citations(edges):
        return [{"predicate": edge[0], "quote": note["text"][edge[9]:edge[10]], "start": edge[9], "end": edge[10]}
                for edge in sorted(edges, key=repr)]

    expected = labeled_graph(note["expected"]).edges
    changes = {"entities": before.entities != after.entities, "states": before.states != after.states,
               "directed_relationships": {edge[:9] for edge in before.edges} != {edge[:9] for edge in after.edges},
               "non_schedule_citations": non_schedule_edges(before) != non_schedule_edges(after),
               "other_bound_quotes": other_quotes(before_candidate) != other_quotes(after_candidate),
               "unscored_members": before.unscored_members != after.unscored_members,
               "binding_rejections": control["binding_rejected_members"] != variant["binding_rejected_members"]}
    return {"changed_graph_components": [name for name, changed in changes.items() if changed],
            "gained_exact_citations": citations(expected & (after.edges - before.edges)),
            "lost_exact_citations": citations(expected & (before.edges - after.edges))}


def _candidate_digest(row):
    return row["candidate"]["candidate_digest"] if row["candidate"] else None


def _score_draw(notes, arms, cached, saved_arms, *, include_guard=True, check_against=None):
    scored = {}
    for arm, (raw, digest) in arms.items():
        saved = saved_arms[arm]
        if (raw["mode"] != "live" or not raw["complete"] or raw["eval_split"] != "validation"
                or saved["source_report_sha256"] != digest or saved["stanza_assets"] != cached.metadata
                or saved.get("stanza_replay_profile") != STANDING_TEMPORAL_BASELINE_PROFILE):
            raise ValueError(f"expected a complete live validation arm replayed with the frozen Stanza profile: {arm}")
        original = replay(notes, raw, cached, **_REPLAY_OPTIONS)
        if check_against is None:
            _verify_control(arm, original["cases"], saved)
            for row, frozen in zip(original["cases"], saved["cases"], strict=True):
                if any(row[key] != expected for key, expected in frozen.get("normalized_graph_counts", {}).items()):
                    raise ValueError(f"current graph counts differ from the saved control: {arm} {row['id']}")
        else:
            for row, previous in zip(original["cases"], check_against[arm]["current"]["cases"], strict=True):
                if _candidate_digest(row) != previous["candidate_digest"]:
                    raise ValueError(f"label correction changed the bound graph: {arm} {row['id']}")
        variants = {"current": original}
        if include_guard:
            variants["confirmation-guard"] = replay(notes, raw, cached, protect_schedule_confirmation=True,
                                                    **_REPLAY_OPTIONS)
        arm_results = {"source_report_sha256": digest, "prompt_assets": raw["prompt_assets"]}
        for name, evaluated in variants.items():
            answers = []
            for note, control, row in zip(notes, original["cases"], evaluated["cases"], strict=True):
                counts = {field: row[field] for field in (
                    "expected_entities", "proposed_entities", "matched_entities", "expected_edges", "proposed_edges",
                    "matched_directed_edges", "matched_exact_citations", "expected_event_states",
                    "proposed_event_states", "matched_event_states", "scored_graph_exact", "binding_rejected_members",
                    "schedule_repairs",
                )}
                changes = _graph_delta(note, control, row) if name != "current" else {}
                answers.append({"id": row["id"], "language": row["language"],
                                "candidate_digest": _candidate_digest(row), **counts, **changes})
            arm_results[name] = {"scores": evaluated["scores"], "cases": answers}
        scored[arm] = arm_results
    return scored


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uncertain-comparison", required=True, type=Path)
    parser.add_argument("--standing-regression", required=True, type=Path)
    parser.add_argument("--stanza-config", required=True, type=Path)
    parser.add_argument("--stanza-assets", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("the output already exists")
    notes, original_digest = load_corpus(_ORIGINAL_LABELS)
    corrected, corrected_digest = _load_corrected_labels()
    standing, standing_digest = load_corpus(STANDING_TEMPORAL_CORPUS)
    arms, manifest_digest = _load_comparison(args.uncertain_comparison, notes, original_digest, UNCERTAIN_EVENT_WORKFLOW)
    saved_bytes = (args.uncertain_comparison / "direct-uncertain-events-stanza.json").read_bytes()
    saved = json.loads(saved_bytes)
    raw, raw_digest = _load(args.standing_regression / "direct-standing.json", standing, standing_digest)
    standing_saved_bytes = (args.standing_regression / "direct-standing-stanza-baseline.json").read_bytes()
    standing_saved = json.loads(standing_saved_bytes)
    if (saved["comparison_sha256"] != manifest_digest or saved["corpus_sha256"] != original_digest
            or standing_saved["corpus_sha256"] != standing_digest or raw["workflow"] != STANDING_ONE_CALL_WORKFLOW):
        parser.error("the saved Stanza replays must match the pinned validation reports")
    analyzer = create_analyzer(args.stanza_config, args.stanza_assets)
    analyzer.prepare(("en", "es"))
    cached = SimpleNamespace(analyze=lru_cache(maxsize=len(notes) + len(standing))(analyzer.analyze),
                             metadata=analyzer.metadata)
    original = _score_draw(notes, arms, cached, saved["arms"], include_guard=False)
    audited = _score_draw(corrected, arms, cached, saved["arms"], check_against=original)
    regression = _score_draw(standing, {"original": (raw, raw_digest)}, cached, {"original": standing_saved})
    saved_digest = sha256(saved_bytes).hexdigest()
    draws = {
        _ORIGINAL_LABELS.parent.name: {"corpus_sha256": original_digest, "saved_stanza_sha256": saved_digest,
                                      "arms": original},
        _CORRECTED_LABELS.parent.name: {"corpus_sha256": corrected_digest, "saved_stanza_sha256": saved_digest,
                                       "arms": audited},
        STANDING_TEMPORAL_CORPUS.parent.name: {"corpus_sha256": standing_digest, "arms": regression,
                                             "saved_stanza_sha256": sha256(standing_saved_bytes).hexdigest()},
    }
    report = {"eval_split": "validation", "additional_provider_attempts": 0, "stanza_assets": analyzer.metadata,
              "stanza_replay_profile": STANDING_TEMPORAL_BASELINE_PROFILE, "baseline_options": _REPLAY_OPTIONS,
              "guard_options": {**_REPLAY_OPTIONS, "protect_schedule_confirmation": True},
              "uncertain_comparison_sha256": manifest_digest, "draws": draws}
    digest = _write(args.output, report)
    print(f"Saved label audit and schedule confirmation comparisons to {args.output} ({digest}); no provider calls")


if __name__ == "__main__":
    main()

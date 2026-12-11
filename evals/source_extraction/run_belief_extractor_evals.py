"""Compare live Luna and native Stanza through the read-only direct class."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from datetime import UTC, datetime, timedelta
from getpass import GetPassWarning, getpass
from hashlib import sha256
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile
from time import perf_counter
from types import SimpleNamespace
from warnings import catch_warnings, simplefilter

from belief_extractor_eval_fixture import NOW, SCOPE, GraphFixture, rule_pack
from stanza_runtime_class_evals import ScoredGraph, labeled_graph, score_graphs, scored_graph_exact

from memorii.core.semantic_ingestion.belief_entity_contracts import (
    AttestedOrigin,
    BeliefPolicy,
    EvidenceRule,
    GraphSnapshot,
    IdentityCoverage,
    ScalarValue,
    SourceEgressPermit,
    SourceMessage,
)
from memorii.core.semantic_ingestion.belief_entity_extractor import BeliefAwareEntityExtractor
from memorii.core.semantic_ingestion.open_luna_stanza_profile import OpenGraphStanzaPack
from memorii.core.semantic_ingestion.stanza_candidate_extraction import StanzaCandidateExtractor, StanzaCandidatePack
from memorii.core.semantic_ingestion.stanza_luna_fewshot import LUNA_GRAPH_PROMPT, luna_graph_examples

_CORPUS = Path(__file__).with_name("belief_extractor_fresh_en_es.jsonl")


class EmptyGraph(GraphFixture):
    """Use an empty scoped snapshot for both arms without importing gold."""

    def __init__(self):
        super().__init__(identities=lambda key: IdentityCoverage(key=key, status="complete"))

    def open_snapshot(self, *, scope, as_of):
        assert scope == SCOPE and as_of == NOW
        return GraphSnapshot(scope=scope, token="snapshot:73", expires_at=datetime.now(UTC) + timedelta(minutes=1))


def _live_key():
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        with catch_warnings():
            simplefilter("error", GetPassWarning)
            try:
                key = getpass("OpenAI API key (hidden): ").strip()
            except (EOFError, GetPassWarning):
                raise SystemExit("Run in Terminal or export OPENAI_API_KEY in your shell.") from None
    if not key:
        raise SystemExit("No OpenAI API key entered.")
    return key


def _controlled_failure_sdk(**_):
    # Every attempt reaches the real transport. Only its SDK call is replaced.
    return SimpleNamespace(responses=SimpleNamespace(create=lambda **_: SimpleNamespace(status="failed")))


def _scope_proposals(result):
    """Project the typed result into the existing strict graph scorer."""
    entities = set()
    edges = set()
    states = set()
    unscored = 0
    for member in result.entities:
        if member.proposed_type:
            entities.add((member.proposed_type.casefold(), member.span.start, member.span.end))
        else:
            unscored += 1

    def occurrence(endpoint, citation):
        found = {(member.span.start, member.span.end) for member in result.entities
                 if (member.literal == endpoint if isinstance(endpoint, ScalarValue) else member.reference == endpoint)
                 and citation.start <= member.span.start < member.span.end <= citation.end}
        return next(iter(found)) if len(found) == 1 else None

    for relation in result.relationships:
        if relation.basis == "inferred":
            continue
        citation = relation.span
        subject = occurrence(relation.subject, citation)
        if relation.predicate == "action_state" and isinstance(relation.object, ScalarValue) and subject:
            states.add((*subject, str(relation.object.value).casefold()))
            continue
        target = occurrence(relation.object, citation)
        attributed = (relation.attribution_span.start, relation.attribution_span.end) if relation.attribution_span else (None, None)
        if subject is None or target is None:
            unscored += 1
            continue
        edges.add((relation.predicate.casefold(), *subject, *target, relation.polarity, relation.modality,
                   *attributed, citation.start, citation.end))
    return ScoredGraph(entities, edges, states, unscored)


def _make_extractor(mode, config_bytes, assets, model, allowed):
    packs = [OpenGraphStanzaPack.model_validate(item) for item in json.loads(config_bytes)["stanza_packs"]]
    if {pack.language for pack in packs} != {"en", "es"} or len(packs) != 2:
        raise ValueError("The comparison requires one pinned Stanza pack each for English and Spanish.")
    manifests = {pack.language: pack.manifest() for pack in packs}
    analyzer = StanzaCandidateExtractor.from_packs({
        language: StanzaCandidatePack(manifest=manifest, asset_root=assets)
        for language, manifest in manifests.items()
    })
    english, spanish = rule_pack("en"), rule_pack("es")
    qualification = english.model_copy(update={
        "facts": english.facts + spanish.facts, "actions": english.actions + spanish.actions,
    })
    policy = BeliefPolicy(
        policy_id="bilingual-runtime-eval",
        rules=tuple(
            EvidenceRule(scope=SCOPE, key=key, source_classes=("staff",))
            for key in ("task_lead", "schedule", "action_state", "performed_by", "work_target",
                        "assigned_performer", "planned_work_target")
        ),
    )

    def authorized(message):
        return message.scope == SCOPE and (message.source_id, message.revision, message.digest) in allowed

    def permit(message, selected_model):
        if not authorized(message) or selected_model != model:
            return None
        return SourceEgressPermit(
            source_id=message.source_id, revision=message.revision, digest=message.digest, scope=message.scope,
            model=model, expires_at=datetime.now(UTC) + timedelta(seconds=30),
        )

    key = _live_key() if mode == "live" else "controlled-fallback-key"
    return BeliefAwareEntityExtractor(
        extractor=analyzer,
        manifests={name: (manifest.contract().manifest_digest, manifest.contract().analyzer_fingerprint)
                   for name, manifest in manifests.items()},
        selection_digest=sha256(config_bytes + b"\0" + model.encode()).hexdigest(),
        model=model, credential_resolver=lambda: key, sdk_factory=None if mode == "live" else _controlled_failure_sdk,
        processing_is_authorized=authorized, current_egress_permit=permit, qualification=qualification, policy=policy,
    )


def _summarize(rows):
    counts = Counter()
    for row in rows:
        counts.update(row["scores"])
    return {
        **dict(counts),
        "notes": len(rows),
        "exact_graphs": sum(row["exact_graph"] for row in rows),
        "origins": dict(Counter(row["origin"] for row in rows)),
        "qualified_relationships": sum(row["qualified_relationships"] for row in rows),
        "fallback_attempted": sum(row["fallback_attempted"] for row in rows),
        "provider_attempts_lower": sum(row["provider_attempts"]["lower"] for row in rows),
        "provider_attempts_upper": sum(row["provider_attempts"]["upper"] for row in rows),
        "median_latency_ms": round(median(row["latency_ms"] for row in rows), 1),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("live", "fallback"))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default=os.environ.get("MEMORII_EXTRACTION_MODEL") or "gpt-6-luna")
    args = parser.parse_args()
    corpus_bytes = _CORPUS.read_bytes()
    notes = [json.loads(line) for line in corpus_bytes.splitlines()]
    if Counter(note["language"] for note in notes) != {"en": 8, "es": 8} or len({note["id"] for note in notes}) != 16:
        raise ValueError("The comparison requires 16 unique notes, eight for each language.")
    run_model = args.model if args.mode == "live" else "controlled-stanza-fallback"
    allowed = {(note["id"], "eval", sha256(note["text"].encode()).hexdigest()) for note in notes}
    config_bytes = args.config.read_bytes()
    extractor = _make_extractor(args.mode, config_bytes, args.assets, run_model, allowed)

    rows = []
    for note in notes:
        source = SourceMessage(
            source_id=note["id"], revision="eval", digest=sha256(note["text"].encode()).hexdigest(),
            text=note["text"], observed_at=NOW, scope=SCOPE, language=note["language"],
            source_class="staff", actor_id="actor:eval",
            origin=AttestedOrigin(origin_id="origin:eval", occurrence_id=note["id"]),
        )
        start = perf_counter()
        result = extractor.extract(source, EmptyGraph())
        latency_ms = round((perf_counter() - start) * 1000, 1)
        bounds = result.provider_dispatch_bounds.model_dump()
        diagnostics = result.source_diagnostics
        origin = diagnostics.origin or result.outcome
        counts = score_graphs(labeled_graph(note["expected"]), _scope_proposals(result))
        exact = scored_graph_exact(counts)
        rows.append({
            "id": note["id"], "language": note["language"], "latency_ms": latency_ms,
            "origin": origin, "fallback_attempted": diagnostics.fallback_attempted, "exact_graph": exact,
            "provider_attempts": bounds,
            "qualified_relationships": sum(row.qualification == "qualified" and row.basis != "inferred"
                                           for row in result.relationships),
            "scores": counts, "result": result.model_dump(mode="json"),
        })
        print(f"{note['id']}: {origin}, {counts['matched_exact_citations']}/{counts['expected_edges']} exact relationships, "
              f"{'exact graph' if exact else result.outcome} ({latency_ms:.0f} ms)", flush=True)

    summary = {language: _summarize([row for row in rows if row["language"] == language])
               for language in ("en", "es")}
    report = {
        "mode": args.mode, "entrypoint": "BeliefAwareEntityExtractor.extract", "model": run_model,
        "case_count": len(rows), "corpus_sha256": sha256(corpus_bytes).hexdigest(),
        "attempts_kind": "live_luna" if args.mode == "live" else "simulated_failed_dispatches",
        "prompt_id": "luna_graph_extraction:v1",
        "prompt_sha256": sha256(LUNA_GRAPH_PROMPT.encode()).hexdigest(),
        "few_shot_examples_sha256": sha256(json.dumps(luna_graph_examples(), ensure_ascii=False).encode()).hexdigest(),
        "stanza_config_sha256": sha256(config_bytes).hexdigest(),
        "by_language": summary, "cases": rows,
    }
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, delete=False) as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        temporary_path = Path(output.name)
    temporary_path.replace(args.output)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Report saved to {args.output}", flush=True)
    if args.mode == "fallback" and any(
        row["provider_attempts"] != {"lower": 3, "upper": 3} or not row["fallback_attempted"] for row in rows
    ):
        raise SystemExit("At least one note failed to reach native Stanza after the three controlled failures.")


if __name__ == "__main__":
    main()

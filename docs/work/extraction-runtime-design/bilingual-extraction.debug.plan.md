# Bilingual source extraction coverage and role isolation

- Work type: debugging
- Delivery fidelity: Level 2, offline extraction through the production package and ordinary rule grounding
- Status: complete for the local extraction and code check-in scope
- Coordinator: Codex
- Created: 2026-12-03
- Last updated: 2026-12-03
- Parent WorkPlan: None
- Related evidence: [Graph-first extraction evaluation](../../../evals/source_extraction/README.md)
- Baseline: merged `958a5abca3e8e29eb56cc5a94844b64e60a3a740`
- Branch: `codex/bilingual-source-extraction`

## Expected behavior and scope

Expose source-local bilingual graph proposals from the Memorii package. Bind
typed entities, relationship roles, event state, and source citations without
an LLM or network. Pass explicit English ownership candidates through the
ordinary rule grounding contract. Other graph proposals are for source analysis.
Preserve governed admission, writer authority, and certification scope.

## Reproduction and hypotheses

The frozen prototype completed one exact graph in the 50-note evaluator,
returned 34 empty graphs, and produced one invalid graph when its action
target extended forward into a postposed Spanish subject. End-to-end controls
distinguished the case-local role-boundary defect from a bad expected citation.
The actual invalid item used the person's exact span as an event. Broader
coverage loss came from bounded prototype frames and the English-only default
candidate policy. Alternative citation boundaries explain some scoring misses,
but not the 58 directed relationships entirely missing from that run.

## Correction and proof

The production package uses closed, language-owned symbolic sentence frames.
Actor and event are independently captured in both orders. Quotation and
nonassertion scope withhold affirmative edges. The legacy extractor reuses
explicit owner candidates and still performs its existing grounding checks.
Typed source-local graph proposals are a read-only result. They introduce no
persisted identity or approval path. The 50 authored graphs and the frozen
prototype live under `evals/source_extraction` outside the wheel.

The local owner for the diagnostic corpus is the README command under
`evals/source_extraction`. Production unit regressions live in the existing
core suite. Runtime code, unit proof, and checkout-only evaluation artifacts
have no new CI job or external deployment.

## Completion evidence

The test reviewer independently reconstructed the 50 exact original labels
and reproduced the three-lane comparison. The correctness reviewer found
compound-action binding, question and attribution scope, duplicate claim ID,
and custom registry regressions, then reran the fixed cases successfully.
Twenty-eight focused source-graph cases and 270 total affected unit tests
passed with warnings treated as errors. Ruff and Pyright passed. The
[evaluation report](../../../evals/source_extraction/README.md#verified-results)
records 155/160 entities, 59/76 exact relationships, 73/76 relationships without
exact citation matching, and 38/50 exact graphs from the production API.

`remaining_validated_p1_p2: []` for this bounded source-candidate change.
Broader grammar coverage, state-aware type inference, and governed activation
for bilingual graphs need separate evidence.

An isolated wheel reproduced all three 50-note result lines. The installed
package handled the inverted Spanish assignment with no spaCy on the import
path. The setuptools build emitted package-data discovery warnings. The
installed test and evaluator treated Python warnings as errors.

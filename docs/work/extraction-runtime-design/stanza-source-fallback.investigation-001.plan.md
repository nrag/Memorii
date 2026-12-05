# Offline Stanza source graph comparison

- Work ID: stanza-source-fallback
- Work type: investigation
- Delivery fidelity: Level 1, a local developer comparison before activation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-03
- Last updated: 2026-12-03
- Parent WorkPlan: None
- Related WorkPlans: [Parser-backed extraction proposal](parser-backed-extraction.plan.md)
- Canonical inputs: [Frozen graph corpus](../../../evals/source_extraction/labels.jsonl), base `592a0c26`
- Expected outputs: Opt-in parser-backed graph proposal API, offline Docker predictions, English and Spanish scores

## Objective

Measure whether local Stanza named-entity recognition and Universal Dependencies can replace language-specific sentence frames in Memorii's symbolic backup.

## Completion Contract

Run both English and Spanish model packages against every frozen note. Verify exact source slices, typed candidate graph integrity, and assertion withholding. Compare the observed entity, directed-edge, citation, and full-graph counts against the symbolic prior. Record the qualification status and leave activation to the governed design when its parity conditions are met.

## Scope

Implement a side-by-side source-graph candidate path and an offline benchmark. Keep governance, persistence, and the existing default extraction entrypoint outside this slice. Release profile activation, independent parser corroboration, and a new blind corpus belong to later qualification.

## Constraints And Invariants

The normalizer uses source character offsets and explicit role evidence. A language pack supplies lexical meanings, model assets, and scope vocabulary. Only an explicit offline asset manifest selects a Stanza model. The path produces candidate data and has no graph writer.

## Identity And Coordinate Hygiene

The new behavioral names describe parser source-graph proposals, typed syntax, and the executable comparison. Existing source and entity identities, corpus files, and persisted protocols are retained.

## Change Impact And Verification Closure

The core changes are the parser proposal module, its package export, and reuse of the Stanza loader in the existing linguistic adapter. The comparison entrypoint belongs under `evals/source_extraction/`. Local proof consists of the frozen corpus run and focused parser, incumbent, and adapter regressions. No production gate or release workflow is changed.

## Production Entrypoint Bindings

`memorii.core.memory_evolution.extract_parser_source_graph` explicitly accepts a syntax analyzer. The offline comparison composes it with the existing Stanza loader, verified per-language resources, and a Stanza-to-typed-syntax adapter. The configured active writer still uses its existing selection and qualification.

## Sources Of Truth

[Semantic ingestion architecture](../../design/semantic_ingestion_architecture.md), Section 3.4, governs source analysis. The graph contract determines offsets, entity types, and relationship identity. The frozen corpus determines comparison scoring.

## Current State

The refined parser candidate found 145 of 160 exact entities, 56 of 76 directed edges, 48 exact citations, and 26 exact graphs. English scored 73 of 80 entities and 30 of 38 edges. Spanish scored 72 of 80 entities and 26 of 38 edges. All 50 outputs had valid source coordinates. Two edges missed the annotated endpoint boundaries, and the candidate emitted none on mention-only notes.

## Assumptions And Open Questions

Stanza NER tags cover ordinary named people and organizations. Repository-specific project and service types require domain vocabulary and syntax. Parity with the existing symbolic path remains an empirical question.

## Milestones Or Experiments

Compare the parser candidate path to the same 50-note regex-frame baseline. Classify misses by entity span, relation qualification, and citation boundary. Exercise explicit denial and an unsupported language through the new candidate entrypoint.

## Progress Log

- 2026-12-03. Built the model image and added the opt-in candidate entrypoint and focused regressions.
- 2026-12-03. Ran both languages over the full corpus. Misaligned mention and event boundaries caused the predicate and endpoints of otherwise plausible edges to miss the gold graph. Added refinement based on universal token and dependency roles.
- 2026-12-03. Reran all 50 notes in a standalone Docker container with the refined candidate. Repeated the focused parser, incumbent, and normalized-adapter tests.

## Evidence Log

- Docker image `memorii-stanza-eval:1.14.0` built with Stanza 1.14.0.
- The original corpus SHA-256 is `37d0ef86000a8cab35d9ca04c2b1895fde3b18020cf03d0bb4d1551a6a94c8f5`.
- Initial scores are supported by the `stanza-before-span-refinement/` predictions and resource inventory in the paired proposer-eval results bundle.
- The refined run is recorded in `results/few-shot/stanza-extraction.jsonl` and `results/few-shot/stanza-variant.json` in the same bundle. The resource inventory includes the per-language asset digests.

## Decision Log

Use Stanza for local mentions and syntax, and use deterministic role policies for typed edges. Keep the incumbent as the installed default while the side-by-side evidence is collected.

## Review Log

The refined offline Docker run passed 40 tests with one skip for a separately provisioned installed analyzer asset bundle. The custom English and Spanish Stanza runs both executed the selected downloaded models. This comparison carries no release approval.

## Blockers And Limits

The 50 notes are a development corpus. The installed governed parser profile has different packaging and qualification requirements.

## Next Action

None. The Level 1 comparison is complete.

## Outcome And Retrospective

Stanza NER and dependencies support a local graph candidate with small language vocabularies. The original extractor scored 73 of 76 directed edges and 38 exact graphs. The refined candidate remains opt-in because it trails that coverage, with the largest remaining gap in Spanish. A later trial should prioritize deadline expressions and missing argument attachments on fresh notes.

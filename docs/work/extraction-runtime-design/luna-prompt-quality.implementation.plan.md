# Direct Luna prompt quality and Stanza citation replay

- Work ID: luna-prompt-quality
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction experiments
- Status: complete at Level 1
- Coordinator: Codex
- Created: 2026-12-04
- Last updated: 2026-12-04
- Parent: [Luna demonstration and citation experiments](luna-examples-and-stanza-citations.implementation.plan.md)
- Baseline: `codex/bilingual-source-extraction` at `592a0c26`, with existing uncommitted extraction work

## Objective and scope

Compare independent entity-typing and directed-relationship guidance against
the exact one-call draft used in the LLM-IE comparison. Share one control
output between the two pairs. Apply identical local citation trimming to the
three saved arms. Keep all work in the direct evaluation path and preserve the
production class, source binder, response schema, prior prompt assets, and
exact graph scorer. Live quality remains an operator experiment.

Canonical sources are `docs/design/prompt_contracts.md`,
`docs/design/semantic_ingestion_architecture.md`, the saved prompt fingerprints
and proposals in `/private/tmp/memorii-llm-ie-live/llm-ie-comparison.json`, and
the existing direct transport, binder, Stanza replay, and scorer.

## Completion contract

- Freeze eight new English and eight new Spanish notes with exact source spans
  independently materialized from labeled graphs.
- Verify the original request matches the saved draft, each variant changes
  only its designated information, and each arm dispatches once per note at
  the controlled SDK seam.
- Replay both safe citation trims with real Stanza on prior saved proposals.
  Verify that the same Docker launcher replays the new three-arm report and
  rejects mismatched artifacts without requesting credentials.
- Provide the operator commands and distinguish local verification from live
  quality. Keep existing worktree changes and execute no agent integration.

## Changed surfaces and authority

- `luna_prompt_quality.py` owns evaluation prompt deltas for source-described
  types and relation direction. The relationship arm also corrects the label
  in the existing containment demonstration as a request-local substitution.
- `run_extraction_evals.sh` dispatches `direct live compare-prompt-quality`
  through `luna_direct_class_evals.py` and the installed
  `StanzaOnlyLunaTransport`, the typed source binder, and the existing scorer.
- `direct replay replay-prompt-quality` invokes
  `luna_stanza_citation_replay.py`. It verifies the frozen corpus, selected
  notes, comparison identity, and exact arm report hashes, then runs the shared
  analyzer with networking disabled. The trim pass preserves required bound
  evidence and rejection outcomes. The model cannot authorize a rewrite.
- `prompt-quality-holdout-v1` and the loader digest authorize the new corpus.
  Existing corpus digests and scoring code are unchanged. CLI, asset, and
  fixture names describe behavior. There are no persisted-schema changes,
  migrations, or CI gate changes.

## Evidence and review

- An independent corpus writer froze 16 notes under SHA-256
  `0170535d77f44e6d4f14eaf5214c98cc77cdab652efb1bc7d810ffe54207cd95`.
  Materializer verification and independent span checks passed.
- Focused read-only review reproduced all 16 control request envelopes against
  the old draft and verified exact isolation on 32 variant requests. A shell
  check confirmed live and offline routing. Clarified a prompt instruction that
  could be read as inviting free-text. No P1 or P2 findings.
- The independent citation writer verified 14 focused tests. Installed-source
  Docker replay with real English and Spanish packs recovered four more exact
  citations from the previous article-only result. English moved from 6/9 to
  8/9 and Spanish from 5/9 to 7/9. Complete graphs stayed at 5/16, and there
  were zero provider attempts. See
  `/private/tmp/memorii-prompt-citation.91o9oJ/stanza-comparison.json`.
- A network-disabled installed-source suite passed 49 tests with warnings
  treated as errors. The focused comparison and mixed-report rejection test
  passed again after adding exact arm report fingerprints. The shell launcher
  replayed all 16 saved notes per arm with real Stanza and zero provider calls.
  Controlled artifacts are under `/private/tmp/memorii-prompt-quality-final.gcnf5m`.
  Ruff, shell syntax, and whitespace checks passed.

## Remaining evidence

The live effect of either prompt variant is unmeasured. The 48 recorded fake
SDK dispatches establish request and scoring mechanics only.

## Next action

Run the documented live direct comparison from the operator's credentialed
shell, then score the three saved arms with the offline Stanza launcher.

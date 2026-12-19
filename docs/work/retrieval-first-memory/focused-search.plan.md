# Focused search and packet comparison

Work type implementation. Level 1 direct synthetic experiment inside the Level 2
retrieval trial. Complete for the direct experiment. Coordinator owns evaluation. Base codex/extraction-recovery
e47a5dfaa9670ab6a93ca363322d9462667a4f0a. Related context-and-completeness.plan.md.
One bounded milestone. The pre-existing uncommitted evidence_reading keychain
and assessment changes remain in place. The separate release checkout is out of scope.

## Scope and contract

Compare focused search, complementary selection and their interaction for six
and twelve whole originals on the approved 32 EN/ES cases. Hold the question,
authorized snapshot, reader byte cap, hint receipts, semantic and reranking models
and original evidence grading fixed. Audit all label sets separately. No model
transmission, live answers, host, native policy, schema migration or release.
No inferred link is trusted. Preserve evidence limitations and attribution.
References are memorii_spec 10.6, memorii_storage_details 1.4, event_model,
IMPLEMENTATION_RULES, retrieval_first_memory (search and comparison),
message_retrieval_ownership, semantic_temporal_retrieval and prompt_contracts.

## Entry points, ownership and proof

- Preflight map_search (read only, inherited model) traced two synthetic callers
  DirectComparison and vineyard_replay plus separate native recall. The full
  pool blocks follow-up, and hits per query hide dangling references.
- search_writer (sole writer for core and its unit tests, inherited) owns
  message_search and evidence_selection. Opt-in bounded search within the
  existing population, grounded anchors, no uncharged retry, revision closure,
  independent speakers and byte limits. Verify missing, repeated, failed,
  already present and full-pool behavior in test_message_search.
- Coordinator owns the direct evaluation and documentation. Saved journal
  projections, isolated offline PG and Qwen3, freeze before joining labels,
  cross-check baseline packets, per-question paired gains and losses. Keep
  earlier DirectComparison and CLI settings available. No persisted change.
- audit_evidence independently reads only the bilingual workbook. Record
  role proposals separately, no edits to reviewed answers or strict evidence.
- Inputs under /private/tmp/memorii-evidence-review/luna-postgres-9xbnutfb
  and evidence-en-es-approved.json in the evidence-en-es-rttrqbnf review folder.
  Inspect the exact prior manifest and receipts, validate population and cut.
- Validate via Python 3.12 with PYTHONPATH=memorii:evals/source_extraction,
  python -B -W error -m pytest -p no:cacheprovider on the core search tests
  and evidence_reading, scoped ruff and type checks. No change to pr-gates,
  CI or release status. No implementation/test identity may encode a world
  or plan coordinate. Rollback is leaving experiment options off.

## Progress

Baseline is 17/32 complete selected, 76/98 matched. Zero follow-ups. Contract
requires run evidence, actual paired counts and limitations, independent focused
review and unresolved concerns logged here before closure.
The direct replay requalified 814 saved projection receipts over 20 exact
captures. It never dispatches. Eight real sizes and policies use each capture,
then predictions are sealed before rubric joins. An initial Docker attempt
in focused-packets was interrupted at one case before grading. Do not use it.

Review ledger (inherited model, read only). bounded_spec confirmed P2 tier 2
runtime changes_required for a forward satisfying an apparent second account.
bounded_correctness confirmed P2 tier 2 runtime changes_required for an
identifier lookup credited without the connecting original. Both are common
multi-message scenarios, though neither was proven to affect this sample.
bounded_tests duplicated the forward concern and found two verification
issues (not applicable, changes_required): guard arm identities and repeated
canonical lookups. Fix these before scoring. audit_evidence independently
reviewed all 16 bilingual pairs and found overinclusive evidence requirements.
Keep recommendations separate from labels. No public contract changes.

Remediation froze at implementation digest
83585c3eb4ef641e9b94b86929f9e39b553c8adc35b8315c801b96a88e81c317.
Via-seed results retain their connector and do not independently satisfy
the original need. Forwarded copies no longer prevent a search. Guard tests
exercise duplicate rewrites, omitted evidence and the exact eight policies.
bounded_correctness independently exercised the two original probes and
approved the fixes, with eight targeted tests. Coordinator scoped checks on
Python 3.12.16 with warnings as errors passed 155 tests plus the isolated PG
worker check in the earlier Docker preflight. Ruff 0.17.6, Pyright 1.1.414
and git diff --check passed on changed code. No claim of full CI parity.

Reviewed trial in /private/tmp/memorii-evidence-review/focused-packets-reviewed
uses the README module invocation with the above inputs. First eight controls
match prior packets and rankings. Preserve all policy differences, including
cases where the packet size changes the subsequent search. Proposed role
audit in Evidence-role-audit.json beside the workbook (SHA-256
0fae265eb3883e91512874aa98610f792c832b962eeb3ccb834d1a1c6b331e3c)
marks 18/98 references as context. No role data enters the strict scorer.

## Verification and outcome

The offline replay finished in 3,453 seconds. Run from the extraction-recovery
checkout with the project virtualenv and PYTHONPATH=memorii:evals/source_extraction.

```sh
python -B -u -m evidence_reading.retrieval_trials \
  --source /private/tmp/memorii-evidence-review/luna-postgres-9xbnutfb \
  --labels "$APPROVED_WORKBOOK" \
  --out /private/tmp/memorii-evidence-review/focused-packets-reviewed
```

Use a fresh output path for another run. The completed comparison.json has
SHA-256 51202875da503d6c3ecce464a043693096a2f5e912b702e278a104d3794bf8d0.
All 32 baseline rankings and packets exactly matched. Independently recounted
256 rows, verified membership, text, byte and candidate bounds, every charged
anchor and admitted source, and strict evidence tallies. No new paid calls.

| Policy | Six complete | Twelve complete | Sources at six | Sources at twelve |
| --- | --- | --- | --- | --- |
| Baseline | 17 | 20 | 76 | 83 |
| Focused | 18 | 21 | 77 | 84 |
| Complementary | 12 | 23 | 73 | 86 |
| Combined | 15 | 23 | 75 | 89 |

Denominators are 32 questions and 98 mandatory references. Focused retrieval
raises complete pools from 27 to 31. Combined at twelve gains seven questions
and loses one versus baseline six. It issues 22 searches. Nine pools change
between the two combined sizes. The selector overweights shared references
in several cases. Focused six marks incomplete support on 14 questions that
have full strict sets. Do not promote the heuristic as a sufficiency rule.

Separate diagnostic after collection: on frozen focused twelve candidates
pass the saved order to evidence_selection.select in ranked mode using
strictly descending ordinal scores, original reasons, snapshot links, twelve
messages and 24,000 bytes. All first twelve fit, each admitted result selected
with its connecting seed. The strict tally is 27/32 and 91/98. This omits the
English independent assignment evidence recovered by combined selection.
No fresh search or downstream answer score is implied.

Paired-retrieval.html, Paired-retrieval.csv, Ranked-replay.json and
Evidence-role-audit.html are beside the workbook. The diagnostic role
proposal would change original coverage to 22/32 and citation completeness
to 14/32. It has no scoring authority. The two reviewers' P2 runtime defects
and two verification findings are resolved. The test baseline is the scoped
suite under memorii/tests/unit/core (test_message_search, test_message_projections,
test_retrieval_planner) and evals/source_extraction (evidence_reading,
evidence_labeling, grounded_reader, vineyard_replay). No gate or rollout
claims. No outstanding step for this experiment. Future live answer quality,
policy choice and independent generalization are outside scope.

# Verification of the grounded reader design

Applies to the Level 2 retrieval trial. All paths are relative to the
extraction-recovery checkout at c0d837c4f81973146e6bf2fc5422f73e6856c8c7
with the protected inputs in [the design record](design.plan.md).
This is a design verification packet. No product or prompt change.

## Entrypoint preflight

The read-only mapping pass preceded the reader edit. Coordinator checked
the caller inventory and the selected evidence flow. Run rg over
memorii/memorii for `RuntimeSidecar.for_managed_installation(`,
`NativeSourceService(`, `_native_sources.recall(`, `native_recall_candidates(`,
`/v1/runtime/source/recall`, `/v1/runtime/source/search` and `reader_routing`
as literal strings. Check the eval launcher separately. Production paths
below start in memorii/memorii, experiment paths in evals/source_extraction.

| Binding | Trigger and authority | Owner, operation and outcome | Callers and proof |
| --- | --- | --- | --- |
| Existing installation | tools/runtime_operator.py:1488 validates owner capability, publication and enrollment before RuntimeSidecar.for_managed_installation at 1512 with administration, credentials, enrollment, spool, live recovery and topic | core/harness_state/sidecar.py:407 constructs NativeSourceService. runtime-source-grant issue-native or revoke uses separate owner, signed operation and current generation via native_source_release.py. No reader permission | One installed factory and one constructor. integration/test_installed_native_operator.py and test_runtime_source_authority.py |
| Existing recall | Two host clients, Pi and OpenClaw, POST /v1/runtime/source/recall with bearer, task and exact source. OpenClaw excludes its turn | sidecar.py:432 validates body. native_sources.py:389 rechecks operation, enrollment, separate read grant, epoch, task and principal. Read transaction calls native_recall_candidates(connection, namespace=namespace, task_id=request.task_id, stop_after=257) at 414. Validate original through core/provider/runtime_source_authority.py and receipt. Up to four recent messages in chronological order with protected release or denial | One service caller and one query caller, stores/sqlite/native_receipts.py:67. unit/core/test_native_receipt_indexes.py. Skipped rows do not establish complete search |
| Planned local search | Existing first binding section steps 1-7. Owner-only runtime-source search, immutable deterministic profile and exact enrollment on one managed instance | Proposed NativeSourceService.search carries verified credential, local request, profile and captured authority to the constrained transcript plan. Recheck cut and suppression before protected evidence, no match or typed failure. No reader invocation | Zero installed search callers. Remains disabled. Unchanged parent proposal, future installed path proof required |
| Synthetic reader | run_reader_routing.sh invokes reader_routing.__main__ and run.run. archive.prepare verifies previous calls, exact selected IDs and delivery order | At the selected packet boundary pass only released originals, visible metadata, clock, numbered statements, permitted hints and policy to the direct evaluation reader. No labels, hidden corpus, grading state or host authority. Validate proposals before policy.apply. run.collect fixes routes before use, seals predictions before report.assess. Reader failure preserves retrieval. No memory write | One eval launcher and zero production imports by design. Today replays earlier calls and optionally runs split checks. A fresh cross-world pipeline remains to be implemented. Never depend on archived answers at runtime |

## Paired evidence

On 2026-12-17 verified the local archives under
`/private/tmp/memorii-vineyard-replay/`. The original report paths are
optional for understanding and implementing the design. Their seals bind the
prototype inputs rather than a product build.

| Folder | Seal | Verified observations |
| --- | --- | --- |
| reader-live.1gf1dndd | f83ac0a9a7a9c7aeaac00fbc05b4008b8f4919ac29fa0d8bd473886a53716d7c | Same 18 selected packets, 42 statements and required sets. Grounded 32 to 36 |
| decisions-qv-live.64ev_cp0 | 4955142c814203d127328f15e8038a8e5d9f390d21c6a235fe981e9ac0bb63e6 | Rebuilt previous archive, 37 grounded. Two clock calls. Frozen temporal controls b8a104ed51169ee939ac2d987fc0641500d674e879b6050f772bb842c4b8c6f9 |
| routing-live.ka5e25dj | 36018cff6d41c005f920cc390dd9a2a3c7fe8c4013df5026cdbdd49fa4a69fd4 | Verified 198 cells, 462 judgments and 36 accepted new requests. Replayed offline, no provider spend during review |

Reproduction with original inputs: use reader_routing.archive.prepare,
derive signals with policy.signals before reading proposals, rebuild the
manifest, then run.collect with a non-network Collector that checks the
request digest against replies and validates the requested schema. Compare
the fingerprint of [experiment, routes, predictions, links, requests,
replies] with the seal. Recompute report.assess and usage against previous
and new receipts. Compare by history key and claim ordinal including
question, expected verdict, required IDs and packet order. Repeated measurements on the same judgments are one development sample. For the final comparison, the routed policy and
the two equally accurate alternatives agree on every verdict and cited
ID set. Across arms, routing alone lost a transfer prerequisite. Inspect
contact/1, revision/1, handover/1, revocation/1 and recurrence/1 for missing
support, scope, late signature, revoked slip and incorrect reopening.
Identifiers here refer only to saved evaluation rows. Local tests use
controlled transport. The repository's default replay cannot fill the
split variants without their saved replies.

## Verification and failure matrix

| Boundary | Positive, negative and adjacent cases | Required observation |
| --- | --- | --- |
| GR-01 source and selector | Same task, other enrollment, corrected or suppressed version, future hints, missing pointers, raw-only comparison, absent and below-cutoff mention, competitor with shared code | Both approved indexes searched, whole original still retrievable, no leakage or unsafe deletion. Record every lost bridge at fixed budget |
| GR-02 passage and batch | UTF-8 accents, adjoining and overlapping slices, repeated occurrence, multiple premises, quote copied to wrong source, reordered, missing, duplicate or foreign ordinals, quoted or nested extra fields and version aliases | Bind exact bytes, reject whole bad proof or malformed batch, never count one source twice. Reordered valid rows preserve the result. Full passage coverage required for incidental disagreement |
| GR-03 temporal | Earlier, equal, late, absent signature, changed subject, superseded cutoff, ambiguous zone or day, other candidate pair, conflicting date precisions | Signed arithmetic for explicit decisive roles only. No inferred event or time. Other claims remain eligible |
| GR-04 routing | Missing ancestor, competing tasks, one and many sources, reordered votes, retired parent and sibling claim, incomplete or both proofs | Masks independent of optional replies. No novel records, cross-claim influence, duplicate charges or invalid reversal. Compare routed and all-call controls |
| GR-05 resolution | Opposed verdicts, lone challenge, unchanged verdict, one or two check agreement, rejected rebuttal versus failed initial proof, reason contradicts polarity | Preserve one intact proof or unresolved. Check strict score and blinded semantic judgments separately. History changes must move the intended claim only |
| GR-06 operations | Repeated delivery, no model authorization, concurrent attempts, changed registration, cancellation, crash between response and receipt, unknown charge, late or malformed reply | No cross-run reuse or side effects. Preserve completed work, charge attempts, withhold incomplete results. Native search disabled on invalid profile, old clients and stores unchanged on rollback |
| GR-07 comparison | Permute protected labels without changing input, cut before correction, paired alternative proof sets, unknown or unanswerable parts, identical final requests, EN/ES with separate actors | Predictions unchanged by hidden labels. Freeze before grading, report omissions, losses and cost. Never treat translations or repeated arms as independent worlds |

## Continuity proof checks

The accepted invoice contact path starts at source 420. Sources 653 and
1121 continue it. Source 1143 replaces 653, then 1571 establishes a
further fact on 1143. It must be legal to select 1571 as current. When
every post-origin step is a further fact, there is no qualifying link.
A contrast by itself cannot advance the current source. Reject a retired
parent, a child of a contrast, or a stale current source. Preserve a
sibling opposing proof. In branches/1, both fact-only continuity checks
stay rejected and the second statement can still be corrected.

Local in-memory mutations of the saved contact/0 transition list through
decision_checks.proposals.continuity verified the positive terminal
assignment, missing identity step, retired parent, contrast parent and
stale terminal without changing the fixtures. Across 24 eligible checks,
eight of ten accepted proposals contain a further fact. Seven rejections
have facts alone after origin and fail for lack of a qualifying link.

## Identity, environment and evidence gates

| Surface | Existing identity and class | Disposition and proof |
| --- | --- | --- |
| Canonical Markdown | retrieval_first_memory.md, behavioral | Retain, link and section checks |
| Plans and reports | Design and investigation paths, experiment letters, requirement and finding IDs, evidence digests | Planning and evidence only. No product identity is derived from these values |
| Protocol and stored records | Existing local packet version 1, status/limitations and source identity | No schema or migration change. Reader tables describe internal data, no serialized name, new registry, event or permission |
| Code, tests, fixtures, CLI, CI | Existing owner symbols, operator proposal, model/prompt registrations, archives and commands | Retain references only. No new durable identifier, workflow, pin, timing field, vector, generator or exception. A future implementation must choose behavioral names and register prompts under the governing contracts |

Use Python 3.12 on the Mac with the shared environment. From the extraction
root use PYTHONPATH=memorii:evals/source_extraction. Run
`python -B -m pytest -q -p no:cacheprovider evals/source_extraction/{state_evidence,state_focus,reader_checks,decision_checks,reader_routing} memorii/tests/unit/tools/test_identity_hygiene.py memorii/tests/unit/core/test_prompt_contracts.py`.
Result 525 passed, three conditional prompt skips. Key checks include
test_quote_ranges_and_rejections, test_clock, test_identity,
test_priority_and_conflicts, test_route_visibility and test_matrix_and_resume.

From memorii run `python -B -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json`.
This is the field-aware check referenced by pr-gates.yml. Existing mutation
tests cover M1, M2, M3, C2, R22 and SIA-R22 in identifiers and typed fields,
including the Markdown and compatibility cases. Retain BM25, genuine versions,
exact backed legacy entries and typed traceability. No blanket exclusions.
Validate local links, examples, heading targets, table widths, changed paths,
report fields and candidate hashes. No generated authority or PR job consumes
this changed design as input. No new enforcement, CI run, Linux deployment,
provider qualification, independent reproduction or implementation claim.

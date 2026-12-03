# Debug the installed live replicate

- Work ID: debug-live-replicate
- Work type: debugging
- Delivery fidelity: Level 3, first production rollout
- Status: active
- Coordinator: Codex
- Created: 2026-12-01
- Last updated: 2026-12-01
- Parent WorkPlan: [Governed live certification](governed-live-certification-design.plan.md)
- Related WorkPlans: [Directory admission](governed-directory-admission.plan.md), [Installed directory milestone](milestones/directory-writer-and-intake.plan.md)
- Canonical inputs: `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c`, installed directory wheel `e5d38b020e8e1a7496eb580126297a10ef22cede19c8c6ac5e0e200bf5a0e79d`, [runtime benchmark](../../design/memory_evolution_runtime_benchmark.md), [certification](../../development/benchmark_certification.md)
- Expected outputs: deterministic diagnosis, governed replicate execution seam and verified release qualification on the full candidate

## Objective and completion contract

An installed `run-replicate` must run every original scenario through the
authenticated durable writer and current scoped production reads. The evaluator
must align and judge only after the runtime releases its result. The certificate
must bind the exact installed revision, signed fixture version, original policy
and individual observed attempts. Closure requires an installed success and
equivalence-class negative checks, affected artifact and aggregate checks,
independent review, and the release gates requested by the owner.

## Scope and constraints

Preserve the original corpus, roles, queries, expected results, provider limits,
matrix and thresholds. Keep the deterministic historical harness and diagnostic
fixture trust in their existing roles. No production record may be created
outside the canonical writer. Preserve the user's benchmark document, whose
worktree blob is `02682bc142a6342d589a5a622cb61e0d5394d2ba`.

## Incident, timeline, and reproduction

The installed `run-replicate --seed 19 --replicate 0 --storage-root <fresh>`
raised in `run_runtime_scenarios` before provider configuration, client
construction, storage initialization or artifact emission. The same error
reproduced on both the unchanged `a3d18a5f` installed package and the current
verified directory wheel. Both runs used Python 3.12 from outside the checkout,
with the installed module origin recorded, no OpenAI API key and an audit hook
that rejects socket connection and DNS. The failure precedes the local
directory changes. The exact introduction belongs to further revision history
analysis, not the causal proof.

- [Baseline transcript](/private/tmp/memorii-replicate-debug-lg7JH9/baseline.log)
- [Current installed transcript](/private/tmp/memorii-replicate-debug-lg7JH9/checkpoint.log)
- [Four-arm composition probe](/private/tmp/memorii-replicate-debug-lg7JH9/composition-probe.log)

## Hypothesis and experiment ledger

| Hypothesis | Discriminating experiment and signal | Status |
| --- | --- | --- |
| Missing model configuration or provider credentials stop the run. | Both package entrypoints reject at runner composition before the live safety resolver. A separate dry probe uses a rejecting SDK factory and counts zero initializations in each arm. | Disproved |
| The default only needs the installed provider factory. | Passing the stock factory raises on retired extractor keywords. An adapter that passes only supported arguments opens the real provider and then raises on its unset legacy memory-evolution service. | Disproved |
| The installed suite still selects a retired provider execution contract. | The same visible scenario passes through an explicitly injected historical test harness with `fake_oracle` provenance while the installed factory fails. The independent protected wheel commits and reads the same directory case through the canonical V3 path. | Confirmed root cause |

## Authority chain, affected surfaces, and review

`live_certification_policy` invokes `run_eval`, whose default benchmark
application supplies no legacy factory. The runtime both enforces that old
dependency and calls its retired extractor, raw-ingestion and prefetch APIs.
The pulled-through PR fake-oracle shards explicitly inject their historical
test harness, so their coverage does not exercise live installation binding.
The production host root verifies production bootstrap material. The controlled
directory root separately verifies `scenario_test` material and cannot qualify
the live run. No persisted schema or decoder identity change is required to
decouple the runner from its legacy session.

`correctness_reviewer` traced the complete argument and authority chain.
`test_reviewer` independently identified the fixture callback, artifact and
aggregate binding, and required offline and hosted gates. Existing ownership
read coverage does not establish action, lineage or belief paths.

## Fix and regression strategy

Split runtime execution from grading. Move the historical provider calls to
its explicitly injected adapter and give the governed path a typed intake,
snapshot and checkpoint interface. Preserve scoring and artifact gates, and
bind a specific installed production host before enabling default live
composition. The first governed proof must go through the same runner seam
with controlled provider transport and the original case. Route new support
for unavailable product operations into its owning subsystem.

## Implemented and verified

- The evaluator now selects a typed governed session or the historical adapter.
  Native intake gets observation content, time and caller coordinates without
  oracle IDs or trust scores. Native reads get the original query and caller
  scope without evaluator retrieval-view labels. The historical adapter still
  uses its production prefetch composition.
- The protected route checks the measured activation wheel and exact clean
  checkout. The aggregate independently pins the release wheel and fixture
  enrollment, regenerates the complete world corpus and all companion
  declarations, and checks the invocation signatures. The source and wheel
  identity lives in the bound artifact manifest. Exact corpus and fixture
  control tests reject coherent replacement keys, substitutions, omissions,
  altered corpus hashes and out-of-policy seeds.
- Review and an installed wheel exposed two source-binding cases. The Python
  wheel omits the repository's separately shipped Pi and OpenClaw files and
  the decoder developer README. The verified checkout's ignored files are not
  commit contents. The verifier now hashes committed blobs with the exact
  wheel package projection and rejects an ignored file included in the wheel.
  Verification ran off-checkout against an isolated Git repository containing
  the same captured package sources, with wheel
  `3efa17fe28b8611432b026bace459776556dccd33a70db16d8b932c6db8f14c7`.
  The specification reviewer independently matched the 2,001 installed files
  and both digests. Aggregate tests reject a conflicting revision, package
  tree digest, wheel digest, or unversioned report.
  [Installed source proof](/private/tmp/memorii-directory-startup-0N2Djw/ranked-live-source-final/installed-source-proof.json)
- A protected wheel committed the original Priya and Owen claims and retained
  Iris as unverified contradiction context. All five time cutovers and the
  unchanged judge passed. The directory retry repeated the same request with
  a new SDK attempt. There were three controlled dispatches and zero dispatches
  or writes on exact replay. Plain and unprovisioned measured replicate
  invocations denied before provider construction.
  [Installed proof](/private/tmp/memorii-directory-startup-0N2Djw/ranked-live-source-final/executed-judge-proof.json)
- The review and final source wheels use the same comparison corpus as the
  installed `a3d18a5f` baseline. The final comparison covered all 1,000 worlds
  across 40 policy seeds, including 120 source-trust worlds, and verified all
  1,000 fixture signatures with the scratch enrollment. The corpus and policy
  digests matched exactly.
  [Final corpus proof](/private/tmp/memorii-directory-startup-0N2Djw/ranked-live-source-final/fixture-corpus-governed.json)
- Eight offline simulator and historical runtime workflow configurations
  passed their artifact checks on macOS. The original fixture policy, corpus,
  statistical thresholds and matrix dimensions remain in effect.
  [Offline artifact evidence](/private/tmp/memorii-replicate-debug-lg7JH9)
- The final wheel passed the installed guarded V3 lookup, completed-turn
  reopen, and replacement recovery regressions. Its offline policy preflight
  passed under the unchanged policy. The current focused suite passed all
  116 tests with warnings treated as errors. Scoped Ruff and Pyright passed.
  [Installed regressions](/private/tmp/memorii-directory-startup-0N2Djw/ranked-live-source-final/hermes-regression.log)
  [Offline policy audit](/private/tmp/memorii-directory-startup-0N2Djw/ranked-live-source-final/offline-policy-audit.json)

## Outstanding family and evidence coverage

The independent specification and test reviewers confirmed that the scheduled
entrypoint has no production provisioner or family-complete native session.
The directory result is verified through the dedicated installed diagnostic.
The shared evaluator still needs a typed ranked-read projection and a prefix
audit that distinguishes sealed contradictory evidence from committed graph
claims. The current source planner cannot publish the benchmark's identity
relink/split and execution action transitions. The incident-scoped ownership
case needs scoped ownership input and reads. The ranking and continuation
cases need their production read owners. The shared report path still counts
legacy extraction rows and needs dispatch telemetry joined to canonical
terminals, including actual structured-query attempts. These are open
implementation and verification changes. A claimed list of supported families
does not prove those paths.

The bounded directory case can reuse `build_host_graph_observation_runtime`
with the installed writer, verified registry and activation target. Use an
authorized task cohort seeded by the two committed owner sources to inspect
native V3 records and terminal deltas. Verify the unverified report separately
through its admission, retained source and scope-bound report read. Keep all
25 original observations through the checkpoint and explicitly account for the
20 deliveries outside the diagnostic enrollment. A passing diagnostic cannot
qualify those other deliveries or the complete replicate.

## Gate state and limits

The focused probes made zero live calls. The exact-candidate Linux Durable
Storage suite, push, hosted PR checks, 40-by-2 live workflow, and signing have
not begun for this operation. Validation and closure revision remain open.

## Next action

Wire the installed directory case into the shared evaluator with typed
released evidence and a matching prefix audit, then exercise the real
governed session through the protected entrypoint with controlled transport.

# Create, evaluate and select a grounded relation

- Order: 4. Status: complete at Level 2. Baseline: `3370cdd4`. Implementation: `7651ee8d`. Corrected hosted candidate: `a31d0447`.
- Requirements: partial OLE-01/02/03/04/05/06/08/11/12/13/14.
- Dependencies: scoped recurrent evidence, exact-parent protected lifecycle, and the [bounded relation authoring contract](../design-grounded-relation-creation.plan.md).

## Execution boundary

Use the existing recurrence admission seam in `LearnedRelationCandidateService`
and the scoped owner path. Generalize the closed typed relation declaration
over already registered endpoint, validator, writer and reader capabilities.
Both provider-neutral grounded synthesis and authenticated manual evidence
enter the same core validator. Freeze scope, collision/alias handling,
version/identity codecs and exact-parent compare-and-select. Use disjoint
withheld cases in the paired evaluator, preserve existing history, and
dispatch replay through source preparation and the ordinary semantic writer.
Record any schema version/decoder changes as part of the compatibility
design. Disabling future synthesis must leave approved catalog and facts
usable. No new domain or codec, automatic promotion or cross-scope edit.

## Acceptance and verification

- Exercise a relation genuinely different from `mentors(Person, Person)`
  through endpoint shape or policy and absent from the packaged catalog.
  Generate it from verified retained spans through the installed observer
  and recurrence path. Verify duplicate idempotence, valid typed
  declarations, and deny unknown capabilities, aliases/type collisions,
  conflicting evidence, wrong scope and stale parent without selection.
- With observer and model disabled, submit an owner-authored structured
  candidate. Check the same validator and paired evaluation, zero
  preapproval fact/version changes, then a distinct authorized selection.
  A standalone fact-write port is a separately tracked journey.
- For both creation paths, show the authorized owner candidate-specific
  withheld positives, mandatory regressions, scope and abstention outcomes
  for the parent and candidate, plus any vetoes, before explicit selection.
  An unavailable evaluator does not activate. After selection,
  retry/reopen/replay yields one ordinary authorized change, denied/revoked
  sources yield none, and no-key inspection and recall plus rollback
  preserve historical meaning.

```sh
python -W error -m pytest -q -p no:cacheprovider \
  tests/unit/core/semantic_ingestion/test_learned_relation.py \
  tests/unit/core/semantic_ingestion/test_coverage_recurrence.py \
  tests/unit/integrations/test_hermes_memory_provider_bridge.py \
  tests/integration/test_scoped_context_production_binding.py
```

Add feature-local equivalence tests for direct declaration, alias/overlap,
ordered typed roles, duplicate/retry and ordinary replay/recall. Close
with both creation paths, candidate-specific evaluation and current gates
and targeted review. Record operational behavior separately from unit fixtures.

## Readiness and verification

PR #126 and `codex/durable-delivery-implementation` remain the active v8
delivery surface. Parallel v8 storage recovery and Virtual Employee work
have separate ownership. The preflight mapper traced the registered
candidate, evaluator, writer/replay, catalog projection, and protected
read owners. The coordinator owns the plan and generated pins. The sole
product/test writer owns the implementation. A targeted review covers the
authority boundaries and installed witnesses.

The clean baseline passed 55 learner, recurrence and catalog inspection
tests on Python 3.12 with warnings treated as errors. Targeted pre-code
review resolved three requirements for this slice. Manual admission must
authorize the source independently of the observer and distinguish a direct
user assertion from assistant and forwarded text. Paired results must
distinguish a genuine parent denial from unavailable execution. The two
first-overlay trials preserve existing learned-history rollback behavior.
The previous M3 product and closure runs both passed. The current v8
documentation baseline has a separate hosted run.

The installed prototype reached genuine paired success on both routes.
Reuse of the released schema fingerprint fixed the early isolated writer
availability failure. The shadowing catalog content carries its distinct
fingerprint. The focused reviewer found that a withheld pair could prevent
otherwise eligible observed authoring. The implementation excludes those
references from draft assembly and rechecks independent lineages and
sessions. Original coverage rows remain retained. The final corpus also
checks reported wording against both real arms.

The installed native test identified the existing exclusive completion
fence for captured turns closed as ordinary. This slice exercises
authorized generic retained and native sync-only replay. It keeps that
completion fence and verifies the outcome separately from a suppressed
source. The current combined branch includes separately owned v8 recovery
commits. Their file and manifest updates remain separate from M4 staging.

The installed cross-binding verification found a namespace mismatch. The
local authenticated-source adapter admitted the raw host user ID into a
retained source while catalog recall required the canonical principal in
its namespace grant. An isolated test changed only the grant row to the
canonical principal. That let catalog inspection match but left the fact
unreadable, confirming a persisted namespace mismatch. The local factory
now supplies the canonical user after the original host envelope is
authenticated. Delivery identity is unchanged and exact redelivery reuses
previously retained bytes. The strict read grant remains in place.

The same trial found an independent native replay failure. A sync-only
source admitted without ordinary extraction lacked Step-2 preparation,
which the retained-source pin requires. The repair reuses the guarded
Step-2 publication for the selected source without starting an ordinary
writer. The previously closed native capture returned `revoked` through
its separate existing completion boundary. Both outcomes are covered in
the end-to-end discriminator.

Focused independent review of both repairs found no Level 2 blocker.
The first hosted candidate was pushed to the existing v8 branch and queued
in [PR Gates run 46183179652](https://github.com/nrag/Memorii/actions/runs/46183179652).
An installed reproduction showed that suppression after approval and
before selection previously allowed the ordinary writer to commit from
frozen candidate evidence. The repaired installed replay binding checks
current source, record and task suppression before dispatch. Independent
delta review found no Level 2 blocker. The focused regression isolates the
replay boundary with a passing evaluation stub and checks a durable revoked
receipt and no fact across reopen. The two separate witnesses use the real
paired evaluator.

The compatibility read also now samples the same suppression view as recall
diagnosis before reading its protected snapshot. Both installed read methods
are exercised before and after suppression of a committed native source.
Focused independent review found no Level 2 blocker. On the frozen read
delta, 75 focused lifecycle, catalog, writer, read and compatibility tests
passed. Ruff and Pyright passed. The replay-repair checkpoint is indexed in
[PR Gates run 46183403327](https://github.com/nrag/Memorii/actions/runs/46183403327).

The final candidate `7651ee8d99d4c38ea4544184248b867132c48233` is pushed
and being verified in [PR Gates run 46183663763](https://github.com/nrag/Memorii/actions/runs/46183663763).
The earlier M4-only runs were superseded by the final candidate. The PR
synthetic merge `8dd34dc26b8021762b0d1701164ffced7dafd94e` has the same
tree `083e221a121fcdceaa87be64c85bc763554c1f0f` as the candidate. Focused
checks on the final snapshot passed the 68-test read and lifecycle set,
Ruff, Pyright, and identity hygiene. The source manifest verifies all
1,969 entries. The 19 Package Smoke bootstrap and release-tool tests also
passed from the clean committed archive.

The installed wheel passed the observed witness in 554.53 seconds and the
observer-disabled owner-authored witness in 362.45 seconds on macOS Python
3.12.16. Both block external transport and remove the API key. The exact
wheel SHA-256 is `caa352051c105860a923d60c7999d560b90c0fa204c857d7500f48db554ecab6`.
The committed archive matches the wheel snapshot's Python source and test
bytes. The generic and native sync-only observations each yielded one
authorized fact. Reopen preserved version and recall. Suppressing the
native source removed it from diagnosis and direct protected recall on
both bindings. The ordinary-closed native capture yielded one revoked
receipt. The two work witnesses independently ran the real nine-case
paired evaluator. The same installed wheel passed the signed-in household
bill witness in 729.24 seconds. That fixture exercises the packaged
discover, verified subject and protected recall journey on both bindings
with external transport disabled. The exact source snapshot also passed all
five installed cases, including three replay failure and suppression cases.
Hosted Static Analysis passed and its checkout log verifies the synthetic
merge SHA.

Package Smoke stopped at `proof_candidate_manifest_pin_mismatch` in run
46183663763. The M4 manifest generator wrote a digest followed by a file
name. The installed proof compares the complete stripped file to a bare
SHA-256 digest. The shared v8 commit `fc35e0e1` restored that format, and
the clean `a31d0447` archive validates the exact digest and all 1,970
manifest entries. The actual Package Smoke preparation, installed proof
and rejection scripts passed locally on that archive. The prepared wheel
was installed into a new offline deployment with 23 distributions and
6,220 installed files. Signature, manifest, protected-module and payload
substitution checks passed. The [corrected PR Gates run 46184522131](https://github.com/nrag/Memorii/actions/runs/46184522131)
passed all 60 jobs. Hosted Package Smoke, Static Analysis and Hermes Installed
Image Lifecycle already passed on the earlier corrected v8 head `0e8da266`
in [run 46183959588](https://github.com/nrag/Memorii/actions/runs/46183959588).
Both corrected revisions include the M4 product and witness changes at
`7651ee8d`.

All six hosted shards passed on `a31d0447`. Their CI timing artifacts
also merged successfully against the clean candidate's shard configuration
in a local replay of the hosted merge command, yielding 5,408 test timing
rows. After a runner became available, hosted
[Unit Timing Inventory](https://github.com/nrag/Memorii/actions/runs/46184522131/job/141112524637)
and [Unit Tests](https://github.com/nrag/Memorii/actions/runs/46184522131/job/141123660784)
both passed. The hosted checkout for `a31d0447` was
`25d96d8e4e525be6ba0495c7dae62755f21a7ba1` from `refs/pull/126/merge`.
Its tree matches the branch head at `67c198e81b5abf742ef6dc09565f10f61f9d3e48`.

| Requirement slice | Discriminating proof |
| --- | --- |
| Observed evidence | Three retained direct assertions advance to one durable pending proposal. Redelivery coalesces. Wrong owner, revoked source and stale parent fail closed. |
| Manual evidence | A separate no-key installed scope with observer disabled submits a typed declaration with a retained source span. It reaches the same evaluator. Invalid spans and scope substitutions cannot admit. |
| Paired evaluation | Both withheld positives genuinely abstain or deny in the parent and commit and read exactly in the candidate. Parent positive reads in both arms. Negative and veto cases deny or abstain in both arms. Unavailability leaves the proposal inert. |
| Owner and replay | Approval and guarded selection are separate. Verify zero version or facts before selection, ordinary writer replay after selection, and protected reads using the selected version. Reopen and repeat while checking scope and write dedupe. |
| Compatibility | Preserve mentor identity, owner approval, explicit rebase and existing learned-history rollback. Verify the offline installed work and household bill pair, applicable source pins and hosted jobs. |

## Level 2 closure

Observed and owner-authored `job_shadows` candidates passed real paired
evaluation, explicit approval and selection, and protected replay and recall
without a key. The recorded scope covers the first overlay on the packaged
parent. Authenticated generic and native sync-only sources replay. Native
captures closed as ordinary retain their completion fence. Broader OLE
requirements remain tracked in the index.

The focused product review covered `7651ee8d`. The corrected hosted revision
`a31d0447` retains that M4 implementation and its witnesses. Its shared-branch
changes include the corrected manifest and separately owned recovery work.
The evidence below applies to these named revisions.

```yaml
base_revision: e154eb810d2c28dcaa315995991a09fd4a678d78
reviewed_revision: 7651ee8d99d4c38ea4544184248b867132c48233
tested_revision: a31d04477ea42310353195448ce84fad4a74f8ac
tested_tree_digest: 67c198e81b5abf742ef6dc09565f10f61f9d3e48
tree_state: clean committed archive matching the hosted merge tree
changed_surface_inventory_complete: true
scope_delta_resolved: true
authority_chains_complete: true
required_local_jobs: &local_level2
  - Focused relation, lifecycle, catalog, writer, read and compatibility regressions
  - Installed no-key observed, owner-authored, household and replay suppression witnesses
  - Ruff, Pyright, identity hygiene and source manifest validation
  - Package Smoke bootstrap, preparation, installed proof and rejection checks
  - Timing inventory merge from all six hosted shard artifacts
passed_local_jobs: *local_level2
known_local_failures: []
failure_exclusions: []
workflow_identities:
  - path: .github/workflows/pr-gates.yml
    sha256: 8ff8272b7a5e43d123f71693edafa11cf0988810f8af4c3041cedcf7ae5906af
ci_event: pull_request
ci_executed_sha: 25d96d8e4e525be6ba0495c7dae62755f21a7ba1
ci_executed_ref: refs/pull/126/merge
remaining_validated_p1_p2: []
remaining_blocks_approval: []
remaining_changes_required: []
local_ci_parity: Local macOS Python 3.12.16 installed-wheel witnesses complement hosted Linux Python 3.11 and the platform matrix.
acceptance_gate_inventory:
  - Static Analysis, Package Smoke and Observation Ledger Activation
  - Scoped Context Integration, Hermes Installed Image Lifecycle and Hermes Level 2 Product
  - Unit Tests, all six unit shards, Unit Timing Inventory and Host Container Certification
  - Semantic Ingestion, Benchmark Contracts and their dependencies
github_run_urls:
  - https://github.com/nrag/Memorii/actions/runs/46184522131
pr_head_sha: a31d04477ea42310353195448ce84fad4a74f8ac
pr_base_sha: 885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d
merge_base_sha: 885c7db7ad8bba1aa0dd7d88c8f162d26c3bed0d
required_checks_green: true
```

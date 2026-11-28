# Create, evaluate and select a grounded relation

- Order: 4. Status: active at Level 2. Baseline: `3370cdd4`. First hosted candidate: `cd08e6e7`.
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

| Requirement slice | Discriminating proof |
| --- | --- |
| Observed evidence | Three retained direct assertions advance to one durable pending proposal. Redelivery coalesces. Wrong owner, revoked source and stale parent fail closed. |
| Manual evidence | A separate no-key installed scope with observer disabled submits a typed declaration with a retained source span. It reaches the same evaluator. Invalid spans and scope substitutions cannot admit. |
| Paired evaluation | Both withheld positives genuinely abstain or deny in the parent and commit and read exactly in the candidate. Parent positive reads in both arms. Negative and veto cases deny or abstain in both arms. Unavailability leaves the proposal inert. |
| Owner and replay | Approval and guarded selection are separate. Verify zero version or facts before selection, ordinary writer replay after selection, and protected reads using the selected version. Reopen and repeat while checking scope and write dedupe. |
| Compatibility | Preserve mentor identity, owner approval, explicit rebase and existing learned-history rollback. Verify the offline installed work and household bill pair, applicable source pins and hosted jobs. |

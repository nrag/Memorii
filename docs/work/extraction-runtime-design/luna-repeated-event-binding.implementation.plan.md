# Repeated event binding from field guidance

- Work ID: luna-repeated-event-binding
- Work type: implementation
- Delivery fidelity: Level 1, direct extraction experiment
- Status: complete at Level 1, standing baseline retained
- Coordinator: Codex
- Created: 2026-12-05
- Last updated: 2026-12-05
- Parent WorkPlan: [Anchors and standing relationships](luna-event-anchors-and-standing.implementation.plan.md)
- Related WorkPlans: None
- Canonical inputs: the standing relationship samples and the live 13/16 validation arm
- Expected outputs: two paired validation comparisons with digest-bound offline Stanza results

## Objective and completion contract

Compare the exact winning standing-demonstration arm with the same prompt
and demonstrations plus targeted instructions for relationship and state
anchor fields. Verify the new request in the production class through the
direct runner, including the unchanged schema, source binder, scorer, and
Stanza replay. Verify both launch paths for the user's key and provide the
two-run command. Live model selection follows controlled verification.

## Scope and invariants

The eval runner alone owns the candidate, following the
[prompt contract](../../design/prompt_contracts.md). Two additions address
repeated verbs inside a selected evidence span. Validate on existing or fresh
training-only scope controls before scoring validation. There is one provider
attempt per note per arm per replicate and no provider call during replay.
Leave citation trimming, production promotion, Hermes, and the sealed test
set outside this experiment.

## Changed surfaces and authority

| Surface | Owner or behavior | Verification |
| --- | --- | --- |
| Direct comparison registry and runner | `compare-repeated-event-binding`, standing control, and `event-specific-anchors` candidate | Controlled request verifies the exact baseline digest and isolates two prompt sentences |
| Direct shell and private key launcher | Paired live runs and offline replay into distinct directories | Dry-run launcher and installed replay |
| Tests and docs | Wire regression and operator command | Focused test, shell syntax, and diff checks |

## Evidence

- Before the controlled validation check, EN/ES training cases exercised the
  same actor, changed actor, and an uncertain alternative. Full anchors bound
  the repeated event, the bare verb rejected the overlapping performer and
  completion evidence, and an actor outside the second action's citation
  remained rejected. The uncertain controls supplied mentions only. These are
  binder checks on controlled proposals, with no live provider claims.
- 74 installed direct extraction, prompt, replay, and binder tests passed
  with warnings as errors. The `original` arm matched all recorded wire
  fingerprints of the 13/16 standing variant. The candidate changed only
  the system prompt and its registration digest. Its system prompt SHA-256
  is `a4bf1d166d44d66db0332fc442727951ee8ddaa8d89a96b0752899c290404212`.
- The installed Stanza replay processed 16 controlled notes per arm with
  the same EN/ES model assets and zero additional provider calls. The local
  evidence is at `/private/tmp/memorii-repeated-event-binding-controlled.lRI5po`.
  The manifest and replay SHA-256 values are
  `8b1100d9fa7e9a1690595b73d482cdb676cb9514c96e9672ce501319fad153f0` and
  `a1815d302141dd026a6ea165c01b59922e6b5cbe25eec170bff85e4a4d260552`.
- A launcher smoke check verified two separate output directories, the
  validation corpus, key forwarding only to the live child, stopping on
  failure, and compatibility with the previous no-argument command.

## Decision and next action

The operator completed both live runs on the frozen validation corpus. Each
run used 16 provider attempts per arm. Both replays used the same Stanza
assets and zero additional provider attempts. The complete-graph scores were:

| Run | Standing EN | Candidate EN | Standing ES | Candidate ES |
| --- | ---: | ---: | ---: | ---: |
| 1 | 5/8 | 7/8 | 5/8 | 5/8 |
| 2 | 6/8 | 7/8 | 4/8 | 6/8 |

The candidate recovered the second performer and completion in both English
runs and one Spanish run. In the other Spanish run, both members still failed
source binding. Run 1 also lost an exact standing link and an exact denial
in Spanish. The candidate therefore missed the promotion criteria. Retain
the standing prompt and keep the anchor candidate available for comparison.

The saved inputs and replays are at
`/private/tmp/memorii-repeated-event-binding.n7f24yjd`. Their SHA-256 values are:

| Run | Live comparison | Stanza replay |
| --- | --- | --- |
| 1 | `dc8a4619f2627b00d7c7b62a3e28448af9348eb0beb8298cd30ea93f9a18ecd6` | `567733242ede2578bfc2f4d3281954cc252cb5bb789aa38e0af11b89ffd91aba` |
| 2 | `b28b64bcc9ea2bc784e2ac9100adfbe35ca6def5e1138b7074f5e9f2217a2293` | `097043e50e692561c20ef8dd6a44cd5c2121d2b078bc607e734d4b68b8201d4e` |

The [single-prompt final-test launcher](../../../evals/source_extraction/README.md#evaluate-the-frozen-standing-prompt-on-the-test-split)
is ready for the operator's private credentials. On controlled validation
inputs, 75 installed tests passed and the one-call replay matched the selected
arm's prompt fingerprints and Stanza assets with zero extra calls. A launcher
stub checked the sealed test route without opening any notes.

The operator ran the frozen standing prompt once on the final split. After
Stanza, exact graphs were 6/8 English and 4/8 Spanish, compared with 6/8 and
7/8 in the selection run and 10/16 overall in each validation rerun. All 16
live responses were accepted. Stanza raised the final total from 5/16 to
10/16 with the same Luna outputs and zero additional provider calls. The
report is at `/private/tmp/memorii-standing-final-test.mrhl4vog`; the replay
SHA-256 is `20e0b2936ccb4b86bdd15f96f99074a4d1f49f3559c360dedc7419253d1ee208`.
Future prompt work uses training examples only and measures new candidates
on validation. The final split was not rerun, and Hermes did not run.

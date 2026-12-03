# Diagnose configured directory proposal enrollment

- Work ID: directory-model-enrollment
- Work type: debugging
- Delivery fidelity: Level 3, first production release
- Status: complete
- Coordinator: Codex
- Created: 2026-12-01
- Parent WorkPlan: [Governed live certification](governed-live-certification-implementation.plan.md)
- Governing design: [Governed live certification](governed-live-certification-design.plan.md)

## Expected and observed behavior

The installed controlled directory checkpoint should return Owen with the exact
directory citation, keep the unverified Iris report, and replay without writes or
new SDK calls. Frozen `16905853238ad77430a7b5fefff6d6892f231de9` made the expected
three Luna calls but failed before the scoped read. The reopened writer added
two canonical identity authority records for work that had never committed.
[Installed failure](/private/tmp/memorii-directory-startup-0N2Djw/frozen-16905853/host/checkpoint-output.log)

## Causal evidence

The ingress and egress model mismatch hypothesis is eliminated. The recorded SDK
sequence contains two exact Luna responses and one controlled SDK exception.
The store contains both accepted source preparations and no graph group or
terminal. The normalized model-specific proposal has a different capability
fingerprint from the sole active capability in the diagnostic store. The
diagnostic enrolled the packaged default and the graph owner correctly denied
the unmonitored proposal. Reopen legitimately resumed the unfinished work.
The same installed diagnostic with its packaged default passed on `945b06ba`,
where both capability identities agreed.

## Correction

The diagnostic now initializes monitoring from the composed normalization
policy. Its legacy builders and source-only verification keep their previous
behavior. The production publisher uses the existing signed monitoring path
and must enroll the fingerprint of the selected model-bound policy.

## Closure

Frozen `2aedda05eb68d21f3506113664a7c46a0de50f1b` passed from its installed
wheel `f556db3e7971a8049b75360e2939df2e460713813cff162cb68a94de8487923f`.
The active Luna capability matches both normalized graph authorities. Both
sources published terminals. Exact replay added neither writes nor calls.
The unchanged judge selected Owen with the exact directory citation and kept
Iris as an unverified contradiction. Three physical attempts, including one
SDK failure and its retry, reconcile to two independently reloaded terminals.
The six signed diagnostic tests passed for both configured Luna and stock
policy with warnings treated as errors.
[Installed proof](/private/tmp/memorii-directory-startup-0N2Djw/frozen-2aedda05/host/verified-installed-luna-directory.json)
[Signed diagnostic tests](/private/tmp/memorii-directory-authority-2aedda05.log)

`remaining_validated_p1_p2: []`

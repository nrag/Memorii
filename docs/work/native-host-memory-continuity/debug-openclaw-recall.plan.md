# OpenClaw installed recall failure

- Work ID: native-host-memory-continuity-debug-openclaw-recall
- Work type: debugging
- Delivery fidelity: Level 3
- Status: complete
- Coordinator: Codex main thread
- Created and last updated: 2026-11-29
- Parent WorkPlan: [Native continuity implementation](implementation.plan.md)
- Baseline: `543a2dc2` and the authorized v8 working-tree integration

## Objective And Completion

The [native continuity design](../../design/native_host_memory_continuity.md)
requires current committed evidence in the actual model input within the
existing hook deadline and exact-chat raw boundary. Identify and repair the
omission and verify it on both paired installed correction histories.

## Scope And Competing Explanations

The reported installed failure occurs in an OpenClaw correction history
with five intervening real native turns. After restart, the independent
protected semantic read returns one current replacement. The matched
gateway callback reports unavailable and the actual model input omits
committed memory. The ordering regression is already repaired in the baseline.

Competing explanations are transport queue or cold resume consuming the
shared deadline, raw route failure aborting both reads, shared publication
fence contention, slow semantic assembly, or failure at protected release.
The direct read control does not exercise the same hook, route pairing,
or proxy. Set `MEMORII_RECALL_TIMING=1` in the isolated timing run to log
elapsed time and status. The instrumentation omits payloads, request
identities, and credentials. Preserve the 2 s hook and server release
checks throughout the experiment.

## Evidence And Review

The first traced wheel is
`3be4f6645ee8e6b66ed65cc2fb02dbdfbc5c88bd3416db4597f56948aac02494`.
Its OpenClaw archive is
`0231b41bed781aa3c7a2abef24b1ef4202a46079d219f38cdc48e7a989e794ab`.
Run the full Ada correction history on Qwen 2.5 3B, model ID
`357c53fb659c`. This instrumented working-tree build is diagnostic.

The diagnostic reproduced the omission after five real native turns.
The direct protected read verified the replacement and rechecked authority
at 1,271.6 ms. In the restarted callback, raw recall waited for the
publication fence and returned 503 at 2,030.5 ms. The committed read
completed its assembly at 2,040.9 ms and reached protected release after
its deadline. The actual model input contained the fixed question and
no committed replacement. The delay occurred inside the protected read.

Lifecycle resolution and accepted-label reconstruction independently
decoded and verified the same canonical group primaries while holding the
publication fence. The correction now shares the verified group pairs
within one recall. It retains the canonical verifier, fail-closed
behavior, publication fence, authorization checks, and original deadline.
The correction regression checks the exact verifier call count.

Independent correctness review verified the shared canonical proof.
The reviewer identified that a patched import alias alone could miss
the duplicate decoder call, so the regression observes the decoder body.
The corrected regression passed. On the rebuilt wheel, the
Bob-to-Ada full replay completed the restarted gateway's raw read at
158 ms and its committed read at 1,070 ms, including resume. The fresh
gateway also completed its committed read at 1,041 ms. The reopened
gateway then lost its heartbeat after an 85 s main-thread stall. The
timed raw and semantic callbacks completed, while the live model
checkpoint remains unscored. The failed model checkpoint does not
invalidate the callback timing or satisfy the product proof. The fresh
chat subsequently passed its actual model and host reply checks. The
parent WorkPlan records both evidence hashes.

## Outcome

Both isolated OpenClaw histories with five real native turns passed
reopened and fresh chat with exact installed artifacts. Each model
consumed the current correction and both the model and host returned
the expected owner. The [implementation WorkPlan](implementation.plan.md)
records all eight Pi and OpenClaw request/response identities, the
separate Docker resource failures, and the remaining release work.

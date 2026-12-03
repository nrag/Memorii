# Registered Native Capture Replay

- Work ID: registered-native-capture-replay
- Work type: debugging
- Delivery fidelity: Level 3, for the affected native release journey.
- Status: active
- Coordinator: Codex main thread
- Created: 2026-11-29
- Last updated: 2026-11-29
- Parent WorkPlan: [Installed native memory continuity](implementation.plan.md)
- Baseline: failed installed rehearsal at `d11e96a2`; first reproduction candidate at `379c9843`.

## Objective And Completion Contract

The installed registered-primary OpenClaw correction turn must return its
original signed capture receipt on exact replay. Establish the cause of any
reproduced denial. Prove the correction through the same installed journey
and preserve conflict on changed text, current-grant release checks, the
existing host hook deadline, and exact-chat raw access.

## Incident And Reproduction

The Ada-to-Bob arm on wheel
`8cee4ccc8708b390142a3b88fe862c4fa1c0186ef1347c8b6c84a817f467bebc`
with OpenClaw asset
`ded5d598b846cdcb70cc73f64e575a562186dab2ff4c42ce56bf4dcfa9ad40bd`
accepted the initial ownership turn and its exact retry. The installed
worker published the assertion. The host then successfully captured the
correction, but the driver received HTTP 403 `denied` on the exact
duplicate at `managed_host_journey.py:218`. The retained log SHA-256 is
`87996b9f01f014544d1fabd2b908a52560048f39a28a8a38313ff32faff71d4a`.
Its path is
`/private/tmp/memorii-drev-primary-auto-ada.IW7XG62o/journey.log`.

Replay the byte-identical journey drivers from the candidate test archive.
Use `native_committed_memory_journey.py openclaw Ada --automatic --correction
--registered-primary-before-capture --model qwen2.5:7b --model-timeout 240`
with a fresh installation and witness directory. Keep the local model
digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`.
An exact retry must return the same receipt and changed input at the same
delivery identity must return the existing conflict. Paired post-correction
recall then needs separate actual model-input and visible-reply witnesses.

## Hypotheses And Experiments

| Hypothesis | Evidence and discriminating check | Status |
| --- | --- | --- |
| The sealed writer and native capture overlap while the correction is being processed. | The correction capture had already committed. Compare the same frozen journey on the latest wheel and localize any denial to raw admission, command dispatch or response release before editing. | Open |
| A stale task revision or grant changes raw retry authority. | The assertion replay used the same enrolled credential successfully. If the denial returns, compare the current enrollment and publication coordinates at the failing stage and verify wrong-task and wrong-chat controls. | Open |
| A retained source replay compares producer eligibility incorrectly. | The prior wheel predates the signed first-retention eligibility fix. Reproduce first with the latest wheel and the same host asset and drivers. | Open |

## Sources And Evidence

[Native continuity design](../../design/native_host_memory_continuity.md)
governs signed source identity, processing eligibility and protected
release. [Closure review](../../reviews/long-running-release-eval/2026-11-29-closure-review.md)
requires exact capture idempotency, both authorized chat variants, and
separate cross-chat raw denial.

The exact wheel at `379c984375afd1d41f4030641d318857bfdbb61f` has SHA-256
`2aaef6ba211e5fac87fa23ffda62127268997fab63fb7c623a5d7bc7a00ab400`.
The OpenClaw image is
`8233deb53b0fe64cb15a807957fc50919a3f45c968da6d6d971e10d0d1cd5871`
and the verified model ran against local Ollama 0.40.19. The host asset
and both journey drivers match the original run byte for byte.

The first latest-wheel replay passed the assertion capture, duplicate
receipt, and automatic commit. The correction never produced a
successful host-origin receipt at the observer. Two earlier socket
response writes hit a broken pipe. The driver then failed at
`observe_turn` with `expected one native capture, got 0`. It did not
send the correction duplicate, so this attempt does not determine
whether the original 403 remains. Log SHA-256
`f8f2b80b1d534c3e389d8e7fc6950eede86f46001417cedeb61b6731d`, at
`/private/tmp/memorii-drev-candidate.ahw2qDn2/facts-openclaw-Ada.d9AMKaWw/journey.log`.

The instrumented serial repeat returned both exact receipts with HTTP 200,
rejected changed text with 409, and committed the correction. Its first
neutral turn received three 503 responses after the two-second budget
while automatic processing was still using the publication fence.
This established a separate timing failure and did not reproduce the
original duplicate 403. Log SHA-256
`73af29d866972750c287775941949558ea7670d7c162e5688dabb53f23e09bb8`, at
`/private/tmp/memorii-drev-candidate.ahw2qDn2/facts-openclaw-Ada.jFUBFLoN/journey.log`.

## Confirmed Cause And Recovery

A positive receipt permit can race an ordinary signed publication before
the first socket byte. A deterministic real-loopback test committed the
initial message, assembled its exact duplicate, then used the same
enrolled chat to publish another turn. The original socket returned
403 even though every grant and scope coordinate still matched. A
concurrent semantic publication is another producer of this identical
state transition. The original preserved live trace has insufficient
coordinates to attribute its 403 uniquely to this race.

Commit `27d22858` uses the existing stale-publication retry for native
capture responses. It accepts only a strictly later verified head under
the same installation, repository, generation, trust and epoch and an
otherwise equal release authority. It releases no receipt on the stale
permit. Grant, credential, scope, suppression or custody changes still
fail closed, and the socket and hook deadlines remain two seconds.
The deterministic test observed 403 on `379c9843` and on the fix got
503 with no receipt followed by the identical receipt on retry. All 11
socket tests and targeted Ruff and Pyright passed. The model journey now
waits for the exact generation's due work to settle before testing recall
and proceeding, so a visible projection alone cannot stand in for a
completed worker operation.

## Frozen Journey Follow-Up

The frozen `27d22858` OpenClaw Bob-to-Ada arm passed. The reverse arm
committed its assertion, captured its correction through the real host and
then lost the connection on the driver's extra exact duplicate request.
The traceback ends at `http.client.RemoteDisconnected` in the driver, with
no response or 403. See `facts-openclaw-Ada.dksInAVp/journey.log` and
`journeys.tsv` in `/private/tmp/memorii-drev-frozen.agFGSeFI`.

The existing uncommitted driver patch applies the same bounded retry to
exact duplicate and changed-text probes on a transport disconnect or
retryable HTTP 503. It still requires exact receipt equality and a 409 for
changed input. The host-origin capture, protected recall and model reply
remain independent checks. The same installed wheel, archive and model are
being exercised with only that driver patch in
`/private/tmp/memorii-native-closure-ixvlvd56`. This is a diagnostic of the
extra verification request, with the original two-second product deadlines.

The reverse arm exited zero on that installed wheel. The assertion and
correction each reused the exact signed receipt, changed text still
conflicted, and the older source was absent from the four-message view.
Both reopened and fresh authorized requests received only the corrected
fact from Memorii and the model and visible host replies agreed. The
`facts-openclaw-Ada.NVF5lc4B/journey.log` digest is
`12ddd2cbe2da897e1c1768feaa4663ec68dd501b919935ee597c137f23b03099`.
The overlaid driver digest is
`03afb9ae742423f63b73bf125ca076b244a70ec861d86af23af1b1ee10e89be1`.
The exact native asset and Qwen 7B model were unchanged from the failed
run. This closes the missing real-model correction observation on the
frozen product bytes. Independent review and final qualification still
use the agreed release candidate.

## Next Action

Review the bounded replay driver change and its coverage together with the
current implementation candidate before closing the debugging WorkPlan.

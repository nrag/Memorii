# Installed Native Memory Continuity

- Work ID: native-host-memory-continuity-implementation
- Work type: implementation
- Delivery fidelity: Level 3; DREV-001 is an owner-confirmed release blocker.
- Status: active
- Coordinator: Codex main thread
- Created: 2026-11-29
- Last updated: 2026-11-29
- Parent WorkPlan: [Native continuity design](design.plan.md)
- Related WorkPlans: [Closure review](../long-running-release-evals-closure-review/design-review.plan.md), [v8 remediation](../v8-release-readiness/remediation.plan.md), [Native capture replay investigation](debug-native-capture-replay.plan.md)
- Baseline: `543a2dc2e2ff7287cda314fab01ad98d93c559fd` plus the in-progress v8 recovery edits that the release owner explicitly directed us to build on. Final certification needs an exact wheel and asset revision.

## Objective And Completion Contract

Prove that Pi and OpenClaw can consume older committed memory from Memorii after both a restart of the enrolled chat and a fresh, separately enrolled authorized chat. Run both installed hosts in Docker with a real model and paired histories that change the older discriminant while leaving the final request fixed. Observe real source admission, typed commit, recipient authorization, model-visible evidence and the response. Preserve current transcripts as exact-source and require denial across chat identities. The first-release product contract also includes correction, supported confirmed preference scope and the registered recovery path. Use the [design acceptance matrix](../../design/native_host_memory_continuity.md#verification-matrix) to distinguish narrow milestone proof from closure.

## Scope And Ownership

Use the existing owner CLI, signed sidecar and host callbacks, canonical semantic and preference writers, and per-send authority samples. Concurrent v8 backup, retired authority and installed operator work belongs to its existing owner. Capture attestation changes only enrollment-related hunks of the shared CLI. A separate owner resolves derived use. Model setup uses synthetic inputs and a local inference endpoint. Hosted component model qualification and release signing remain separately governed.

## Milestones And Acceptance

| Slice | Required proof | State |
| --- | --- | --- |
| Owner-attested capture | Installed owner enrolls Pi/OpenClaw. Exact signed receipt seals owner-attested prospective agent and language, legacy ingress remains evidence-only, request cannot supply metadata, rotated scope cannot change it. | Code and focused local tests pass. |
| Canonical derived commit | From the same signed committed delivery, resolve current capture and processing permission, perform governed preparation and typed commit under independently selected source/fact/catalog grants, and preserve identity over interruption or retry. | Explicit correction passes on both hosts. Installed Pi automatic assertion and correction passed. Installed OpenClaw automatic proof and registered processing are open. |
| Protected derived read | Use the distinct recipient credential, task and domain permission. Preserve claim provenance, bounded scope, existing raw boundary, and suppression or revocation at release. Resolve both semantic and supported confirmed preferences through their owners. | Semantic and current local preference routes are wired. The registered original seals fresh enrollment and recall permission. Bounded preference currentness and replacement reissue remain open. |
| Docker live verification | Build exact wheel and assets, run both real host CLIs, prove model input and output for restart and fresh authorized chat, and count alternate context absence and negative controls. | Eight paired corrected-fact checkpoints passed. Pi also passed two automatic and registered-primary recall checkpoints on a newer wheel. Confirmed preferences, the equivalent OpenClaw registered journey and replacement need separate artifact-bound proof. |

## Production Entrypoint Bindings

`memorii-operator runtime-grant enroll-native` into `ManagedHostEnrollment.enroll` and the equivalent sealed replacement command authorize the capture profile. `NativeSourceService.capture` derives opt-in ingress from the current owner-issued command grant and `retain_native_source` seals it with Step-1 evidence. The owner configures the dedicated native deployment and issues independent per-chat permissions through `runtime-memory`. The operator exports the original signed spool entry and submits a typed proposal tied to one exact prepared sentence. The installed Pi context and OpenClaw assemble hooks call `/v1/runtime/memory/recall` with the verified current source. `RuntimeSidecar` resolves the recipient's independent grant and checks it again when sending protected bytes. The adapters inject the typed claim into the request-local model context.

## Changed Surfaces And Compatibility

`NativeCaptureProfile` and `--native-capture-profile` are behavioral schema and CLI names. The profile extends owner intent and command authority, with absent fields omitted from canonical legacy serialization. Current request scopes and raw receipt coordinates keep their behavior. The prospective attestation binds into the signed source and must round-trip the sealed enrollment recovery owner. The focused integration test verifies crossed-session and forged declaration denial. Review profile-policy pin, rotation, downgrade behavior, failure envelopes and release-time authority when the next installed owner is introduced.

## Verification And Review Log

- The capture writer verified the normal CLI path and signed retained source for both host kinds. The real bootstrap text preparer accepted newly attested inputs. Legacy retained inputs rejected preparation with `missing_language_declaration`. Crossed scope and forged capture metadata were denied, duplicate native capture returned the original receipt and attempted profile-changing rotation was denied.
- The writer ran the capture-profile tests, native-source integration tests and the existing normal installed CLI enrollment test. Ten passed. Targeted Pyright, Ruff and `git diff --check` passed. Old and new serializers produced identical bytes for unprofiled enrollment requests, enrollment records, command requests, command grants and nested registry payloads.
- The requirements reviewer confirmed that a prospective declaration is allowed under captured source governance and supplies neither semantic write authority nor recipient read authority. The host mapper identified existing pinned Docker drivers and the exact native request observability boundary. The writer and reader owners remain separate pending composition work.
- An independent capture delta review verified owner-only input, stable legacy encoding, exact profile binding on retry and rotation, and separation from provider or derived authority. No confirmed material issue was found in that bounded slice.
- Ran one real synthetic turn through each pinned Pi and OpenClaw Docker image from `e4810524` with working-tree wheel SHA-256 `da66053f82158ce3120e6dfe8249415fe794da37e66d3763a84560fbf41eda85` installed without dependency changes. Both observed actual responses from local Ollama model `qwen2.5:1.5b` (`65ec06548149`), sealed the owner-attested native source and reused its signed receipt on duplicate delivery. The input/response witness hashes were `62a5890d64add57626868bf0ccce516d244d353732c59df7acc5dc4289f5701b` and `e3f65a9382fdae3004893943f3a70e0b8b76ebec7bebd8aae1d86cdfe263e8e7` for Pi, and `53ce959235dd22dd23e0775726e05b3d4cd1509500210220ec514fe1834ef2f2` and `79f2720212a2f4030c9923c3aea91b821b63827bcb92339509827452a12c11aa` for OpenClaw. These were dirty-tree smoke checks using the existing installed host assets, without a restart or fresh-chat older-memory witness.
- The [loopback model observer](../../../memorii/tests/integration/hostcompat/loopback_model_observer.py) records the exact synthetic request and response bytes, model identity, roles, and completion ID while relaying the HTTP body to the actual test model. Five focused loopback tests passed for byte preservation, JSON and SSE, terminal status, and size rejection.
- Added a signed dedicated native deployment and exact per-chat grants issued by the installed `runtime-memory` owner commands. A read-only recipient cannot process a source, a different chat cannot select the originating chat's scope, and revocation holds when the prior signed positive grant is replayed. The focused grant and legacy capture tests passed.
- The actual writer test committed a supported project ownership fact from the original signed native capture. It returned the same terminal and projection on retry, accepted another raw native capture with the active ledger, and refused after processing grant revocation. Activation must precede the first eligible native source. Splitting control rechecks from the publisher's retained-source verification prevents a nested partition lease during the canonical CAS.
- The installed Docker operator and protected HTTP route passed with snapshot `bd8ec18bd89e1e2c91ffa4b23819dd733fd4c1f3`, wheel SHA-256 `b8f99d03772a8a53127a006139c5d2775963a6caa47813e5b1ebaae0e6a4608e`. After five later observations and a sidecar restart, the exact-source raw view omitted the earlier input and the protected memory route returned the typed committed fact. A fresh credential was denied before its own grant, then received the fact and was denied the original raw source. Revocation denied recall. The eleven host transport checks also passed.
- Both real Pi model contexts returned the correct older fact after restart and in a fresh authorized chat on that snapshot. The earlier fact for this preliminary model probe was captured through the installed signed sidecar endpoint. The full native-host-origin and paired-evidence journeys are separate and must preserve the older-discriminant isolation after compaction.
- Both full native journeys reached the initial source capture with real model responses. OpenClaw exhausted a 4,096-token model window during the neutral turns, so the preflight uses an 8,192-token test configuration. The first concurrent retry hit Docker resource stalls. The [installed journey](../../../memorii/tests/integration/hostcompat/native_committed_memory_journey.py) now exercises each host independently, with native transcript compaction and full model-input inspection.
- The serial OpenClaw run on the preliminary wheel passed the restarted chat and supplied the older fact as the only witness in both model inputs. The model answered Ada in the authorized fresh chat with a complete sentence, which failed that probe's name-only formatting assertion. The exact paired run scores the factual answer and validates the host-visible reply.
- An authorized correction probe reached canonical publication, where an accepted temporal lifecycle carrier without a selected assertion failed the projection's winner check. The fix admits this projection only for a lifecycle transition with no claim-slot coordinates or competing evidence. The existing offline authoring library regenerated the 184 affected registry artifacts. The actual writer committed an ownership correction from the signed native source and the protected reader returned Bob while omitting Ada. The isolated focused test passed in 151.61 seconds. Production packaging and signing retain separate evidence requirements.
- The six current Python writer, grant, capture and generated API-schema checks passed. The five loopback observer tests passed. The current writer integration reads the actual committed projection and checks that only the typed ownership fact is rendered.

### Exact Local Docker Snapshot

Source snapshot `54977a19055dc44b220714349ab47c64152ecbb4` was created outside the repository from the authorized worktree. The wheel SHA-256 is `e2ffa7f45a1f7df725d2e047b41ffd3c0c6e3720eaccef81b262bfcb55125c07`. The Pi and OpenClaw asset archive SHA-256 values are `1a3c933ac47790fd57a7c5ce4c00e7123bfe15fd5cf61fc6cca058fa738c3ddd` and `9f7dc1ffe5066d45dbc2a4b332dc2ef74b2892c190827cb64c08271e132e6881`. Installed archive member hashes matched the manifest. This snapshot identifies a local Docker experiment.

The validation image IDs are `sha256:bf48aa7d70a9ee7d23c0463666fae54be428551e856e0e575b9c143c5482ece6` (Pi) and `sha256:8233deb53b0fe64cb15a807957fc50919a3f45c968da6d6d971e10d0d1cd5871` (OpenClaw). The Ollama image digest is `sha256:7e8c7ba387b11b09dcce1eff1118b1ab433564ed263434a7730c209f2ee346f4`.

| Earlier owner | Host | Chat | Result | Consumed request SHA-256 | Model response SHA-256 |
| --- | --- | --- | --- | --- | --- |
| Ada | Pi | Reopened after restart | Pass | `e011347ad48b060bd471b3c2de418d6b30dfd51eb2e191dc341fe7c3392bc4c3` | `1d2e55de3219cb1b622315c0f3aa52b57852c4dfb9e6c7729e5e6e65eb8f0338` |
| Ada | Pi | Fresh separately authorized | Pass | `00c540834e9889031e0105612366feded035777b4da22e4c97c7ce2977f9becd` | `fcf35a0378bfc4be2456d2db715152585cb32a3a6f3030432d094f69e8c0a8c7` |
| Bob | Pi | Reopened after restart | Pass | `249c884559e3d2301df510c7478e185d99ebae32fc43e647ed8caedd8f8bcc7f` | `e2a899710335b276c967f3ce4f3b0368e754848fc25ab1a2ddc39c81542cc1d9` |
| Bob | Pi | Fresh separately authorized | Pass | `ee3240a5437c84e5eadeb0dc095781003f51724093345b5fe4e27644c81e3960` | `81893cfa7387fc92cf10f2e47073f99d733211d8ced09e229d5239ec0b2e0c3a` |

Both exact OpenClaw arms contained the correct committed owner in the model request after restart, with no other source of the decisive evidence. Qwen 1.5B answered incorrectly in both arms. These are model outcome failures. The serial runner stopped each arm at its restarted-chat assertion, so no fresh-chat score exists for that exact question and model profile.

Correction snapshot `0710862cfb3087da3a803756290090d94b3dd892`, wheel SHA-256 `7eb8d66693aad37d3e2389a66cf8376718ea4711376bf485854ff3866338b3b9`, uses the same Pi and OpenClaw archive bytes and regenerated registry digest `6fdaa2117cca2cbf003a7c8837b2010e7c0840a31a3cc47439a7b0c18784f8bb`. Repeat model qualification rather than carrying the previous wheel's result forward.

| History | Host and real model | Chat | Result | Consumed request SHA-256 | Model response SHA-256 |
| --- | --- | --- | --- | --- | --- |
| Ada corrected to Bob | Pi with Qwen 1.5B | Reopened after restart | Pass | `122adf740f6153a1e60224eca622d7479626c338ceebde87a7a117af9d8f5d9c` | `23afd7a0bf6e82a821e4b470dbd3ce8a62b3e1c31c02b2873bb82f4d052e611d` |
| Ada corrected to Bob | Pi with Qwen 1.5B | Fresh separately authorized | Pass | `39f19bc61a70073e8095d582de4eef4808913fc3f42bbf8fca23f5cf124c0d08` | `4541acf31fb63ea43f00d03a10f06e3723c87b9bb3c0947aa7108b4a7374a2ee` |

Ninety current tests covering replay, installed Bootstrap authority, and typed-value publication passed. Targeted Pyright and Ruff passed. The corrected experimental wheel is being exercised on OpenClaw with Qwen 3B, model digest prefix `357c53fb659c`.

The first two Qwen 3B OpenClaw arms captured and committed the earlier turn and omitted it from the four-message view after five native turns. Their reopened gateway calls failed before a scoring result. One exhausted the earlier 180-second CLI budget. The second lost the gateway heartbeat after its request was accepted. The installed gateway reported post-restart event-loop stalls of up to 124 seconds and heavy SQLite reads while reopening and hydrating the native session. These are unresolved run failures, separate from the Qwen 1.5B factual failures. The Docker runner now waits for the new gateway's ready marker, cleans up the CLI process group on timeout, and continues to the independent fresh chat after a model answer mismatch or CLI timeout.

The Qwen 3B correction run also triggered OpenClaw's independent silent memory flush, which returned provider HTTP 500 on internal agent turns. The test controls now disable proactive compaction and silent memory flush while retaining an explicit native compaction before the restart. This excludes competing memory stores and hidden model calls from the isolation check. [OpenClaw compaction settings](https://docs.openclaw.ai/gateway/config-agents/heartbeat-compaction-and-streaming)

The shorter diagnostic keeps the decisive source as a real native user turn and submits the next five neutral observations through the installed signed sidecar. It compacts the native transcript before restart and checks both authenticated model inputs. On the corrected wheel with Qwen 1.5B, both OpenClaw arms reached the model with the fact isolated to Memorii in both chats. Both reopened chats answered incorrectly and both fresh separately authorized chats passed. The full native-turn history preflight remains required.

| OpenClaw Qwen 1.5B diagnostic history | Chat | Result | Consumed request SHA-256 | Model response SHA-256 |
| --- | --- | --- | --- | --- |
| Ada | Reopened after restart | Wrong answer with correct input | `a00e54a85984380cd702b67c50fe8ac5021a3b0cbd0041fe4fa01e2ce626b8b2` | `931e7e681cd9d975091d5eea56560335b6ec776e38ff7d0aeec89e69368f659d` |
| Ada | Fresh separately authorized | Pass | `21aaf6bca9196da688f85f2f920f6b46ce6a144dfdbcf5908cc8bffeb37a4b2b` | `5cc45ffd5ba7962d0919ebf3745d071d2ba7dd28e32bb8e2967b042612e9c708` |
| Bob | Reopened after restart | Wrong answer with correct input | `ca57fffa5ac760a4c796f08529e0dd4a314fc51fa27fa6a5ab3d3478ee17370e` | `974ea01f95d896f98fd328262f4a585df35d72afbdf8520d338a63a51c52a902` |
| Bob | Fresh separately authorized | Pass | `2c72e8d5e1f5434696ade4d8791d7136d914b43bba5b8dd1437c1a6160f5cac8` | `247a03c0f0c7ca1134594abaa2ff788588759ee4a465bdd096b73c1d29123527` |

| OpenClaw Qwen 3B diagnostic history | Chat | Result | Consumed request SHA-256 | Model response SHA-256 |
| --- | --- | --- | --- | --- |
| Ada | Reopened after restart | Pass | `d4c89b1e318685dcea8a06583caedd5e54a266ce2e3ec2fa03f3e37e40429d1d` | `df29179110b38e2dd132fcab3de8ddf06a9f20877e36f1bae08dc1eef8551e46` |
| Ada | Fresh separately authorized | Pass | `7497ca7ea67cb5aa7e5ebcbc2efcfd34b61233042931dffad8f5544a6888eedd` | `a9648b0422b3d9d6372a16fd2bdf5827f2c5166b9a07f90acbd4798ca590cff7` |

The Qwen 3B Bob diagnostic confirmed the correct protected HTTP response on reopen. The actual model request omitted the committed context. The adapter regression tests identify two deterministic ways to lose a pending recall. An assembly for an unrelated prompt consumed the reservation before checking the prompt, and an unrelated bookkeeping write cleared it. The fix leaves the reservation intact in those cases and preserves one-shot consumption for a matching assembly. The new regression fails with the previous OpenClaw asset and all 11 host transport checks pass with the fix. The live replay still has to establish that the fix addresses the observed omission.

The final full-history correction run on the previous asset captured and committed the original and replacement, accepted five later native turns, and returned only the replacement from the protected HTTP read after restart. Its restarted OpenClaw model request omitted the committed context. The sidecar also reported a loopback disconnect while sending an error response. The exact callback failure remains unclassified. This run stopped at the model-input assertion before entering the fresh chat.

Ordering-fix snapshot `779262ca3e0e261d1f67d1926b1fcfc264f9fb84` has wheel SHA-256 `e8a943b0b07a3c5d4361a6ff9fe5e41b85483895d812a420dcd728909c81df75` and OpenClaw archive SHA-256 `56d06aa9f1b30893619f50a2b721488526ef061b887ac0b09c30fc4ff9d6604a`. Pi archive bytes and the Python writer and registry are unchanged from the correction snapshot. The installed Bob replay tracks protected-route status and fact count separately from model input and outcome.

The isolated Bob replay passed both cells on the ordering-fix snapshot. Each automatically authenticated hook received HTTP 200 and one fact. The request contained the fixed user question and included the older discriminant only in the Memorii block. Qwen 3B and the installed host agreed on the answer. Wrong task and chat, raw source crossing, and revocation were denied.

| OpenClaw Qwen 3B Bob replay on the ordering-fix snapshot | Result | Consumed request SHA-256 | Model response SHA-256 |
| --- | --- | --- | --- |
| Reopened after restart | Pass | `8996017a9d2bf84f90548c9bc9eab01047ab5c54d288284b91254acf498f1e8c` | `61c2a191acee3fa95c5aded8cd53aabf17571fe78bff70269fae94f3bbd7bc40` |
| Fresh separately authorized | Pass | `e2138088ec624a29b6c59cfb91ae2afb0975b854aadb02fc0fd0017f0becf38a` | `a85db4adf86291fc1023358abdf727676a23ff84d67a9904817f709957af773b` |

The full native correction journey on the ordering-fix snapshot again committed the original and replacement, accepted five later native turns, and returned the correct replacement from the protected HTTP control after restart. The restarted OpenClaw gateway logged `Memorii source recall unavailable` before model dispatch. Two sidecar responses disconnected during that checkpoint. The final model input contained the user question and recent transcript, with no committed-memory block. Fresh-chat qualification for this full history remains open. This reproduces the longer-history failure even after the ordering regression is fixed.

The [timed full-history replay](debug-openclaw-recall.plan.md) confirmed that
canonical semantic verification exceeded the shared callback deadline on
reopen and held the publication fence while the raw read waited. The
protected direct read succeeded at 1,271.6 ms. Under the actual hook the
raw request reached its timeout at 2,030.5 ms and the semantic assembly
finished at 2,040.9 ms. Both failed before protected release.

The repair reuses request-local verified group primaries across lifecycle
selection and label reconstruction. Independent code review found that
the publication fence and authority checks are preserved. The corrected
regression observes the shared decoder body so it also counts calls from
an existing import reference.

The exact Docker experiment uses wheel SHA-256
`d646c6f2736fd2c0cb8a2b92f4fcd5ffb1db2bb783aaab9d87fbac2adaa613f3`,
OpenClaw asset SHA-256
`0231b41bed781aa3c7a2abef24b1ef4202a46079d219f38cdc48e7a989e794ab`,
and Pi asset SHA-256
`1a3c933ac47790fd57a7c5ce4c00e7123bfe15fd5cf61fc6cca058fa738c3ddd`.
This working-tree candidate includes the concurrent v8 changes and the
opt-in timing trace. The pinned OpenClaw image uses Qwen 2.5 3B and the
pinned Pi image uses Qwen 2.5 1.5B, as previously exercised.

The corrected verifier-count regression and grant test passed together
with warnings treated as errors. The shared structured read tests and
targeted Pyright and Ruff checks also passed. The local Benchmark
Contract selection initially passed 311 cases and failed its
cross-module private-import guard. Native submission now calls the
explicit native-source ingress owner function. The complete local
Benchmark Contract selection then passed all 312 tests. Deterministic
unit shard 5 passed all 1,098 tests. The [hosted baseline gates](https://github.com/nrag/Memorii/actions/runs/46264115529)
also passed on `543a2dc2`. The Docker experiment precedes the
behavior-preserving ingress rename.

The first replay on the fixed wheel reached a committed-memory turn with
semantic assembly at 516.6 ms. It stopped before restart when the test
driver's offline correction submission exceeded its 190 s subprocess
timeout. Docker sampled the Ollama container above 1,300% CPU while
running native inference. The runner now reserves guest CPU for the
installed host and permits up to 360 s for the offline submit subprocess.
The native host deadline and server response release deadline remain 2 s.
The stopped arm supplies timing evidence only.

The Bob-to-Ada OpenClaw replay committed the correction, captured all
five intervening native turns, compacted, and restarted. The protected
direct read completed after authority verification at 749.1 ms. The
reopened hook's raw and semantic reads completed after authority
verification at 27.5 ms and 754.6 ms respectively. The gateway CLI then
lost its heartbeat with close code 4000 and no completed model checkpoint.
The gateway reports an 85 s main-thread stall. This is a separate
environment failure after protected recall and is not scored as a
successful reopened journey.

The same full OpenClaw history passed the independent fresh chat. The
model and host both answered Ada, the accepted replacement of Bob, and
the fixed question's decisive evidence appeared only in the injected
Memorii block. The test denied the missing and revoked derived grants,
wrong task, crossed semantic source, and the original chat's raw source.
The consumed model request SHA-256 was
`7447cbbb8274653a7301883cb55168ef8c5bb59e20ddec4008fe40f1c61eb224`
and the model response SHA-256 was
`302c208a6b6c9a893987c549fa6460829d1803cd373bd77430d1359e7e3dbb17`.
The whole arm still exits failed because of its reopened gateway failure.

Both Pi corrected histories passed both checkpoints after five native
turns and native compaction. The same question received Bob in the
Ada-to-Bob history and Ada in the Bob-to-Ada history. The decisive
evidence appeared exclusively in Memorii's model input block. Each
model and installed host agreed, and missing or revoked grants and
crossed-source checks denied access.

| Full history on wheel `d646c6f2` | Chat | Model request SHA-256 | Model response SHA-256 |
| --- | --- | --- | --- |
| Pi Ada to Bob | Reopened | `c5bceacea7c21c678f1567ff3777f73504b4355df1ee520e28148783b03679df` | `9edd8e6400a266e455dcdc630c4127d51f0f5db0bdc94d0edc829bbadaae427d` |
| Pi Ada to Bob | Fresh | `eec242054119cc7f5d45dc6b16c68813a9f13b223641dec2c49c4b52d99a668c` | `3faea8ef075e3f062cd05b09330c6cb012b3717749abac56e98c9dda8ae4501f` |
| Pi Bob to Ada | Reopened | `58cbd9421e331198728d46445703e02bec0a94944e281f0a6fee2eb8a89dd0fa` | `c8f1db14f7efbf14d69ad7d85c7fd9ef9844d060b3731d80bec89a35f9ac679c` |
| Pi Bob to Ada | Fresh | `335a53207e3686d9ab7ce483cf9db4c66e1f8edbb530cca5962702e0017fb006` | `3a8ff7665239163695e4be08a461c4e274ad5bf641807e731392773b787ed843` |
| OpenClaw Ada to Bob | Reopened | `bc48da6e94c7a12574e543e3a641aeb8ee595bc50d2fb290d578a7a690ce1f76` | `27f080c441d1a654298928f51404e8fca9f443125c8ea4e94c99afea981c4c1c` |
| OpenClaw Ada to Bob | Fresh | `a0eca0b1a51f0ad4e83799f45ecc9c3ff3171c3799ea2632afe52f6773dbbc93` | `7149d648944559434c85526e9113497aa871840f3e725e7e4de607306cd0119d` |
| OpenClaw Bob to Ada | Reopened | `52f91f148600e5e3494527f43cfaa2ed67c29a6138d18c41cf1a99d301dd506d` | `8330657b95c943f6b0edc1d8f3e5989620dc8e30b89f98f9cbb01cc69e00adaf` |
| OpenClaw Bob to Ada | Fresh | `6e903f39e8174612326d005c703dd03d66aa3a43fdda2bb9cb977d9d2eb295b6` | `545bc4a041d807ecf0280175793826d27ce5e438050d33f820962ad507eb6ce2` |

Both OpenClaw isolated retries exited zero with one resident model.
All eight checkpoints in the paired fact matrix passed on the same
wheel and pinned archives. Both host adapters isolate the current result
to the committed-memory block and exclude the superseded value and
the earlier raw assertion. Wrong task, crossed source, no grant and
revocation denied access. This closes the callback timeout investigation
and verifies explicit structured continuity on this local artifact.

The retry observer records the exact bytes the local model server accepted
even if the gateway disconnects before completing the response. A passing
checkpoint still requires the existing completion and host-reply assertions.
All five observer tests pass with the separate acceptance witness.

Docker recorded out-of-memory events for both first OpenClaw retries
after the Pi runs. The task's Qwen 1.5B process was still resident during
the change to Qwen 3B. The isolated retries unload Qwen 1.5B and reserve
CPU cores 8–11 for the gateway while Ollama uses cores 0–7. The fixed
wheel, pinned assets, model weights, native history and question are
unchanged. Resource failures before the first assertion are unscored.

Thirteen installed-operator and socket integration tests passed on the
worktree, covering registered primary start, restart and backup,
replacement enrollment, revocation and response release. These tests
exercise existing native and custody paths. Native derived-memory custody
still needs its own participant and installed rehearsal.

The active commitment now includes a bounded digest of the native-memory
deployment and grant files when present. The absent field preserves legacy
seal bytes. Inert replacement forbids positive files. Three local custody
tests pass, including rejection of unplanned native authority under the
old seal and exact before/after comparison for a planned effect. This
change does not activate registered derived reads or issue a new grant.

The registered original owner now supports fresh enrollment for an existing
task and recall-only grant issue. Each operation seals its exact successor
before handoff or serving. The five focused custody/authority tests passed
on a frozen source snapshot. The rehearsal committed a real fact, survived
pre-seal and post-seal response cuts, retired the old listener, verified
current recall, and revoked derived access while raw access remained.
Both registered primary CLI tests passed with a failed enrollment seal,
retry, and renewed listener. Three preexisting replacement enrollment
cases passed. The installed Pi rehearsal is queued on wheel
`7063a3692534be7654fe9b0707a57c1ef0db2028916b1354557787632dcf65fa`.

The installed operator now supervises opted-in automatic native project
ownership processing in the unregistered profile. Eligibility is signed
on the exact spool operation and tied to the installation, generation,
catalog and current processing grant. Full capacity holds derived work
and retains raw intake. The frozen automatic suite passed six cases,
including interrupted acknowledgement, terminal reuse without publication
drift, correction, abstention and revocation. Nine spool cases passed.
The installed Pi and OpenClaw automatic rehearsals use wheel
`6e21c98bb72916e8e9d0950dd62206cf85837cb6edc188c5dc09c966c0859653`.

The preference owner now commits and verifies exact candidate and separate
confirmation evidence from signed native observations, and selects a fixed
current key without reading history or writing expiry. Nineteen focused
owner and delegation tests passed. The exact local holder grant has its
own epoch, independent of semantic processing, and current source and
credential checks. Both host transport fixtures send the typed selector
only for a bound native turn. All 13 transport tests passed.

Preference operators issue a local grant with
`runtime-memory grant-preference` and pass an exact signed observation
entry plus typed request file to `submit-preference` or
`confirm-preference`. Confirmation requires a separate holder delivery.
The selected topic and current canonical user-scoped fact/catalog authority
come from the owner-only `--native-preference-topic-file`. The installed
serve composition verifies the same input before exposing the protected
preference route. `Recall preference: <canonical-topic-id>; <key>.` selects
that exact preference in a verified native user turn. The bounded topic
proof becomes unavailable after semantic graph or suppression changes. Raw
native receipts and preference-only writes preserve the proof. A final
release needs bounded currentness or controlled refresh under graph churn,
and the actual model-input and reply evidence on both hosts.

The actual local socket passed in both native source kinds with a
canonical ProductService topic, exact signed candidate and confirmation,
and independent recipient grant. Revocation returned HTTP 403 and
invalidated an assembled permit. The Pi proof invalidated the old pin
after a separate canonical graph write, requalified it, and denied
after canonical grant revocation. OpenClaw denied source-suppressed
evidence. A separate ProductService retraction attempt reached the
semantic planner and failed with missing canonical identity decision.
The successful socket proofs use explicit grant revocation and source
suppression. A follow-up exact-quote control committed the ProductService
retraction. The distinct outer retraction sentence and nested proposition
exposed defects in the Hermes transport and unresolved identity handling.
The [retraction repair](../default-catalog-retraction/debug.plan.md)
committed the explicit nested form on the real canonical writer and
closed zero, multiple, and foreign-target cases with zero effect.

The preference socket rehearsal also passed on installed wheel
`793f79e1ea65aabaf9228fbc362e1fa3b9d79a34bc67f893cee2fe91860a5c27`.
Both native source kinds ran against real local HTTP sockets after
storage reopened, with the package import verified against the staged
installation. This evidence covers protected recall and revocation.
It has no actual Pi or OpenClaw model-input witness.

Fresh native replacement authority remains denied. A new deployment derives
new fact and catalog visibility IDs, while the recovered provider owner
admits only the immutable cutover inventory and verified terminal denials.
A separately sealed positive successor is required before issuing new
authority. Its acceptance batch covers two exact new scope rows, verified
current writer CAS and absence in both the selected materialization and
retained denials, signed prepare/effect/seal, startup and later revocation
and backup, and another older-archive restore. Preserve archived claim
provenance and deny the archived credential and grant files. Registered
automatic processing and preference custody remain unavailable.

The two registry compilers agreed on all 181 entries for the regenerated
registry `6fdaa2117cca2cbf003a7c8837b2010e7c0840a31a3cc47439a7b0c18784f8bb`.
All 58 vectors passed in an isolated source copy. On macOS, the installed
package smoke passed with 23 distributions and 6,245 installed files.
It resolved the retained target and rejected all five installed mutations
and six invalid authority inputs. The wheel SHA-256 was
`3500ebca3c5af9966cfcc8201ea122668eeff82501718a8ddd5f973b50975fed`
and the final local candidate manifest SHA-256 was
`0c0c7be8af3937eaf5919c3add8ffda24008ce550de3fea633e3993db61a7258`.
Copied the reproducible registry proof inputs and refreshed candidate
manifest into the worktree. Independent review identified six packaged
owners missing from the pin list. Added them and repeated the installed
proof and rejection checks. Verified all 2,000 listed source pins. This verifies
local package preparation on the recorded wheel. Hosted Package Smoke
and production signing require the final release candidate.

The next isolated macOS Package Smoke verified 2,097 source pins
and 1,985 shipped application members byte for byte, including the
automatic, primary custody and preference modules. The exact wheel is
`793f79e1ea65aabaf9228fbc362e1fa3b9d79a34bc67f893cee2fe91860a5c27`
with inventory SHA-256
`57ef10ca8d00625197b3f6ca1932b4a3a3354f9091876ac1c7fb86798f9720ab`.
The installed proof verified all five mutation denials and six invalid
authority inputs, plus an installed offline benchmark smoke. It ran zero
live model calls. The checked source-pin manifest is carried in the
worktree. This is local packaging evidence for those bytes.

After the ProductService retraction fix, the same isolated Package Smoke
passed on wheel
`f402165b5f85e3b7d97f44e5f456ba0a7f20bf6f54f5b182eb0d421a389d9246`.
The source manifest pinned 2,097 files at SHA-256
`8c9379bf5a927e5b835a2ade9460a7c6d08b8b646bd7c5e0d63d0f52a925a5a3`.
The installed proof at SHA-256
`1e6dae93136889de9aec4a0fcde75e68662d7228e9e3a13b4e2500ceacefbc22`
verified 1,985 shipped application members, 23 installed distributions
and 6,251 installed distribution files. The five installed mutations and
six invalid authority inputs were denied. The offline installed benchmark
smoke passed with zero live model calls. The SDK OpenAPI bytes agreed with
the wheel. The seven managed Hermes retraction tests also passed against
that installed wheel, including current and historical reads after
retraction and denial of invalid evidence. On the enclosing checkout,
the PR workflow's 303 Benchmark Contract tests and nine installable
fingerprint tests passed again with warnings treated as errors. This
package result and the native journeys on preceding wheels remain
separate evidence.

The first combined automatic and registered-primary run on `793f79…`
reached the installed OpenClaw hook. Both protected reads returned HTTP
200 in under 18 ms before the first assertion had been processed. The
engine subsequently stopped answering even its local ping and Docker
returned exit 125. The queued Pi run never started its host. A normal
Docker Desktop restart timed out. Force-stopping and starting the engine
restored its API. The resumed sequence uses `f402165b…`, the matching
archives and one local model at a time with a six-CPU quota.

On the resumed `f402165b…` Pi run, the real model completed the first
native turn and signed capture reused the same receipt on duplicate
delivery. The sidecar assembled HTTP 200 and sampled authority again,
but the poll received HTTP 403 during automatic publication. The
original trace did not identify which compared field changed. A socket
regression reproduced that response with ordinary capture between the
samples. Only the signed publication differed, and capture advanced the
partition ordinal from 2 to 4. The same race reproduced between response
assembly and its first socket write.

The sidecar now discards the stale bytes with HTTP 503 when the current
head advances within the same verified scope and every other sampled
authority field is equal. It restarts neither the callback deadline nor
an already started socket frame. The real loopback suite passed all ten
cases, including both races, a fresh read following the advance, explicit
revocation, loss of custody and rotation. The old OpenClaw run exhausted
its 150 s model transport budget on its first native turn. It was stopped
after collecting diagnostics. The resumed rehearsal uses the updated wheel
`fd2e6a9c20214a6e7981b088dc47cad709fd052e2e18d3d976e724126a309c4d`
and a 240 s test-model transport budget. The protected hook and response
release budgets remain two seconds.

On `fd2e6a9c…`, the installed Pi callback completed a real turn and
committed the exact signed source. The subsequent direct protected poll
logged `publication-advanced` and returned HTTP 503 at 169.2 ms and
1,472.8 ms. A later poll closed without a frame. The original driver
exited on `RemoteDisconnected` before verifying automatic commit. While
waiting for a committed result the driver now treats a no-frame close as
a bounded retry, like timeout. It still requires the expected positive
result and treats HTTP 403 as a terminal failure in that phase.

The `fd2e6a9c…` OpenClaw retry completed the initial native raw and
semantic hooks in 6 ms and 11 ms. The first real Qwen 3B turn stalled
before signed capture. The OpenClaw CLI exhausted its 300 s watchdog
without a completed model response. This repeats the provider-side stop
with the extended 240 s relay budget. Resume this installed cell on a
runner that can complete the pinned model turn reliably, or qualify a
separately governed real model runner with the same source and asset
identities. No automatic model-input witness was recorded for this cell.

The `fd2e6a9c…` Pi retry with the bounded no-frame handling recorded
automatic publication of the expected original owner and separately of
the authoritative replacement. Both came from real signed native turns.
The driver used the configured source producer with no proposal
submission. After five neutral native turns and native compaction, the
fixture registered independent primary custody and restarted serving.
Both the reopened chat and separately enrolled fresh chat used the
replacement Bob in the real Qwen 1.5B model input and visible answer.
The fresh chat was denied before its sealed recall grant. Wrong-task
and cross-chat raw access were denied. The sealed revocation denied
derived recall after restart while preserving that chat's raw grant.
The run exited zero.

| Pi automatic Ada to Bob | Request SHA-256 | Response SHA-256 |
| --- | --- | --- |
| Reopened under registered primary custody | `384816ec03f0901f9c02c3ebdc448cc6d72815b3400b671a00d03b1859189c65` | `3b7e59cb47dece910c14f9ff6252d09a3be6f4872fbc8e70bf64d53e00dbca24` |
| Fresh with distinct sealed enrollment and recall | `06a93daf52a687e4b172253b033b16fdc09a0c88c79f9d5120ad0311b4ca54ca` | `448d32d4a1ce92bee8f4336ae0b0a32fcfd309bea91b99944f9e865488964aed` |

Semantic assembly took 449.7 ms in the reopened chat and 455.2 ms in
the fresh chat. This run exercised one automatic history direction, and
both automatic mutations happened before primary custody registration.
The earlier explicit matrix supplies both history directions on both
adapters. No local task-owned Docker containers remain.

The rebuilt wheel passed all ten protected socket tests from its installed
imports. Seven automatic processing and registered primary recovery tests
also passed against those installed imports. Local Package Smoke verified
the same 1,985 application files and
6,251 installed files across 23 distributions, five installed mutations and
six invalid authority inputs. The updated 2,097-pin source manifest SHA-256
is `0c2532243c04048c252f34ee3df595dc98eb0020f538c919af001c98b548518c`.
The installed proof SHA-256 is
`ee923033377e1d50c9883bb5caf6d11b440df16199d885823c4c12d5b5804803`.
The new host asset manifest at
`8d82a959f74de3eebfa9b58e2c838bd03cdb13203130f4f7f9e506999c212fe4`
binds the same Pi (`67fc8658…`) and OpenClaw (`1f1249f5…`) archives to
the rebuilt wheel. Its installed benchmark dry run passed with zero live
model calls.

## Blockers And Limits

### Replacement Grant Succession

The resumed Level 3 implementation retains the immutable activation
inventory and adds a separate stopped maintenance operation. It prepares
exactly two canonical positive read rows under the verified recovered
writer, proves absence in both selected and retained authority, and
binds their candidate publication and deployment file to the same signed
pending head. Separate per-chat recall issuance still requires current
enrollment and an independent custody seal. Processing and preference
authority require separate release proof.

The provider inventory comparison passed 14 focused tests for a valid
pair, reused historical IDs, missing or substituted rows, non-pair
mutation, and stale or resurrected terminal denials. The writer admission
and prepared-grant tests passed 188 cases. The shared authenticated journal
parser also passed 11 cases for healthy and resumed finalization, abort and
retry, unsettled intent, and foreign or reordered journal effects.

The first frozen-source semantic-replacement rehearsal passed in 137.65 s.
It recovered a committed SQLite publication before control finalization,
retried after an interruption before sealing, and then served separate
Pi and OpenClaw recipient grants over loopback. Missing grants, wrong chat
and post-restart revocation were denied. The registered primary regression
passed in 20.68 s on the same source. The fixture uses a task without
matching semantic rows for the new native recipient read.

Independent review found a second retry boundary after sealing and before
receipt persistence. A later legitimate enrollment could advance custody
and leave the first already-applied request without a retry receipt. The
owner now persists the signed receipt before advancing custody. A receipt
is returned only when current authority proves that the planned effect
was sealed. The installed-wheel rerun includes loss of the response after
sealing, advancement by a separately authorized enrollment, exact original
request replay via the operator, and registered primary compatibility.
Full populated installed and model evidence stays open.

Package Smoke passed on installed wheel
`268c0ee9a6efd05cf7b3e7e19c7fd9a71588ab9891d6beb4cecded050303ba8f`.
The 2,097-pin source manifest SHA-256 is
`a69c64d18804d058beec4fcd561c1062dece2f6c328d137965c25f2d1d98a1f5`.
The installed preparation proof SHA-256 is
`2418d585e830de330b0c0838f5525849950b0da96f9a48aad2a5008919cef0fd`.
The semantic replacement case passed against those installed imports,
including retry through the operator after custody advanced. The first
combined run used a primary fault injection at the old receipt write
boundary and failed the expected-state assertion. The primary fixture
now injects loss immediately after the actual seal and advances custody
before the original grant retry. The corrected primary test passed in
17.57 s on the same installed wheel. No release-scale backup pause is
claimed for the sealed-successor inventory path.

The later populated replacement case passed in 192.68 s on installed
wheel `614c9fc665b78c6aba8b8e410cdc47a7f1bab6b8e8442239b97f6a65f34fbceb`.
Both fresh Pi and OpenClaw sockets returned Atlas/Bob from authentic
pre-archive native intake and omitted the independently suppressed
Borealis/Ada claim. Both archived-bearer routes returned an exact,
content-free HTTP 401. A fresh bearer requesting archived chat data
received HTTP 403. Subsequent sealed Pi revocation and another restart
still denied Pi while preserving the independently granted OpenClaw
read. Actual model-input and response witnesses on the restored hosts
remain open.

### Sealed Processing Source On A Replacement

The stopped semantic-replacement owner can seal one exact enrolled
native processing source without altering the existing canonical fact
or catalog grants. The typed publication requires the current recovered
writer, an eligible local producer, and absence from the selected and
retained provider state. The frozen test passed both interrupted
publication and interrupted sealing, conflicting operation denial,
exact retry, terminal revocation, denied reissue, and later active
socket serving. The focused 27-test selection and the two-case frozen
rehearsal passed. The source grant alone grants no automatic-processing
permission. The installed worker needs a separate sealed process
authorization and current registered writer composition. An original
registered root also needs an independently bound original writer
context, since it has no replacement writer proof.

### Registered Confirmed Preference Recall

A registered active installation can seal a separate read-only
preference grant for one enrolled chat. Serving requires the same
live custody that authenticated the owner-pinned topic at startup.
The sidecar rechecks custody and existing read release coordinates
before sending bytes. The registered Pi socket case read the actual
confirmed ProductService preference after reopening, denied missing
and wrong-chat grants, retired the prior listener after revocation,
and denied the revoked reader on a newly started listener.
Candidate and confirmation writes in this rehearsal predate custody
registration. Automatic topic refresh, registered writes, and actual
model-input qualification remain open.

The registered writer now uses the existing independently sealed
native grant transition for exact holder candidate and confirmation
permissions. The operator holds current custody across the write and
revalidates the committed signed source, holder, topic, receipt, and
expiry within the final publication fence. The registered rehearsal
passed first grant issuance, interrupted sealing and exact retry, separate
signed confirmation, rejection without a current scope, a prepublication
authority change with an unchanged publication, and independent writer
revocation with continued reader access. The registered fixture supplies
an exact topic resolver. The subsequent canonical ProductService
case passed through the public operator on installed `d2b2bb22`
wheel `ad478f988a5a9b4d0575dd2ab92b43258665c28ce070391e06904b536e581555`
in 32.37 s. The wheel executable also replayed confirmation exactly.

### Model Runner And Retry Diagnosis

The exact `18841b54` wheel `ca6ce2cf…` used pinned Docker harnesses
and local Qwen weights through an isolated Mac-native Ollama 0.40.19
process. The unchanged OpenClaw hooks finished in 15 ms or less.
Metal replaced the failed CPU transport experiment and completed
each of the first four model calls in about 1.5–2.5 s. The automatic
journey reached signed capture and then returned a retryable HTTP 503
on the exact duplicate request. The driver retries only that response
within a fixed bound and still requires the identical signed receipt
and the existing missing-grant and cross-chat denials.

Pi passed four actual confirmed-preference model checkpoints for two
values with the same question on `18841b54`. The initial OpenClaw
check proved the exact selector and confirmed block reached its model
but both reopened responses returned `OK`. The earlier fixture
included value-bearing session labels and `OK` directives in recent
history. The rerun uses opaque session labels and neutral history.

The first automatic OpenClaw replay with temporary-503 retries committed
the assertion and correction and passed the fresh-chat model checkpoint.
The reopened model request also contained the exact replacement, but
assistant replies retained by OpenClaw repeated the value outside the
protected block. A controlled workspace uses value-free acknowledgements
and disables tools to isolate the memory contribution. The OpenClaw
adapter adds static presentation guidance only when authorized committed
data is present, while the value itself remains in the user-data message.

The no-egress local producer accepts an explicit supported ownership
grammar. The semantic reader returns unavailable when its verified
authority inventory exceeds the fixed scan budget. Full DREV-001
closure requires the paths below on a single frozen candidate.

| Required path | Current stop | Evidence required to close |
| --- | --- | --- |
| Automatic native processing | Installed Pi passed. OpenClaw passed Bob-to-Ada in both chat variants and Ada-to-Bob in the fresh chat. The reopened Ada-to-Bob input contains competing native assistant text. The registered replacement worker committed in the retained-fixture diagnostic. | Complete the isolated OpenClaw reverse arm, verify the stock installed replacement worker, and bind registered primary processing to the original writer. |
| Confirmed preferences | Pi has paired real replies. The controlled OpenClaw run passed request isolation in all four cells. Qwen 3B affirmed mint and produced an incorrect peach denial in the reopened chat. | Require four factual model replies and exact current topic verification, including revoked and suppressed cases and registered custody. |
| Registered custody | Active primary enrollment and recall are sealed. The stopped replacement seals its canonical read pair and deployment. On a populated older archive, Pi passed actual model recall and revocation after restart. OpenClaw delivered the surviving fact, but the model's reply failed. | Complete the controlled OpenClaw model reply and stock operator rehearsal, then repeat recovery and rollback with archived and revoked authority denied. |
| Installed package smoke | Registry parity, 2,097 manifest pins and installed rejection proof agree on the rebuilt local wheel. | Bind clean hosted and signed consumer evidence to the final source and artifact identities. |

## Reproducing The Model Checks

Use the pinned Pi 1.7.0 and OpenClaw 2026.11.10 validation images. Install
the exact wheel and matching host archive from the same
`tools/build_native_host_assets.py` manifest in each image's existing
dependency environment. Attach each ephemeral host container to the
loopback network namespace of an Ollama container with
`OLLAMA_CONTEXT_LENGTH=8192`. Use `qwen2.5:1.5b` (digest prefix
`65ec06548149`) for Pi and `qwen2.5:3b` (digest prefix `357c53fb659c`)
for OpenClaw. Mount the host compatibility tests and run the installed
Python with `native_committed_memory_journey.py HOST OWNER --correction --model MODEL --root /tmp/memorii-installed-memory-probe`.
Use `pi` or `openclaw` with each starting owner `Ada` and `Bob`. Run
one native host at a time and reserve VM CPU for the gateway. The runner
uses real native input, the installed operator and sidecar, Pi RPC
compaction or OpenClaw session compaction, and a loopback observer of
the real model. A completed cell reports the actual request and response
hashes.

## Replacement Model And Contract Evidence

The frozen `fc618192f226bd8fd25ee7b27f52c62316cefe0a` wheel
`0bd4fbf0452b2ac24d62408a22eb7133e6a9a959f7f2275521bb660d5a979356`
passes installed package smoke with 27 focused tests. The same source
snapshot passed the installed replacement socket rehearsal, including
interrupted canonical source-grant issuance and sealing, replay, revocation,
denied reissue, and raw scope boundaries. The separate sealed processing
permission and active writer are still required.

On that wheel and Pi 1.7.0 asset
`67fc8658b8ab32c34980d4755cc916122d199c8c72394844aa8e7cb9cec05615`,
the older archive's unsuppressed fact reached the real model in a separately
enrolled chat. The observer matched the visible reply to the completion.
The suppressed fact was absent from the model input. The installed test also
denied recall without the recipient's grant, denied cross-chat raw reads,
and denied recall after revocation and listener restart (182.27 s).

| Model | Request SHA-256 | Response SHA-256 |
| --- | --- | --- |
| Pi Qwen 2.5 1.5B | `628291bbe0a5c0838b9696ffb521d5c75b35afa07b9726c89f25d649d2c756e8` | `ece281500b6cab1d22728c50a183c4b0521831b1ae24c212afefa9febfa9dcc8` |

OpenClaw 2026.11.10 used the same wheel and asset
`2faeb7e9069ee24bec98c5d7e8f74a9f92c0e99b9bdf4a9f186d02f59c0cc851`.
The model received the authorized fact without the suppressed claim
(request `062f13d31d4359c750181e70e2025ee55179c96b0a65551c133fe335811cf0c9`,
response `58d10ee1307e534f00f5b21de261ef9ac7aafda9482e85aabfd6e5d577d7b736`).
The model entered a tool-search interaction and returned a query-repair
response. This failed the confirmed-answer gate. A controlled rerun will
disable optional tools and preserve the same question and provenance checks.

The clean `5f0990f6` checkout passed all 312 benchmark contract and
fingerprint tests in 52.71 s. This fixed the cross-module private import
flagged on `fc618192`. No hosted PR gate result is inferred from this run.

### Controlled OpenClaw Automatic Correction

The same `fc618192` wheel and OpenClaw archive were used with the tool-free
automatic fixture. The Bob-to-Ada arm committed its signed assertion and
automatic correction, retained five later native turns, and verified the
current fact as the unique decisive evidence in each actual model input.
The two host replies matched the corrected owner. Direct checks denied
missing and revoked grants and cross-chat raw transcript access. The
correction was written before primary custody registration.

| Chat | Request SHA-256 | Response SHA-256 |
| --- | --- | --- |
| Reopened | `e0c6e757e9406198fd1d80196439275b5c97c301cdee267a8d53cd1651550482` | `888346440a738bf23e58225940c7b786fa0471d7888d98b52c5dfc20ebfadd2b` |
| Fresh | `041ed77af2db8456b90f23fcc0850d0db830febcee38043721c890a886b53e94` | `c2b6002a1e441679a45563ce8e28eb25557002ef527b18c838761e24e8c706ad` |

The first Ada-to-Bob arm stopped waiting for a later native capture while
concurrent tests were running. The observer now waits briefly for the
in-flight host delivery before asserting one exact signed receipt. On
retry, all five turns passed and the fresh model received isolated
protected evidence and returned Bob. The reopened request also contained
the authorized fact. Three ordinary assistant replies echoed Bob, so
the reopened path failed the causal isolation check. A follow-up gives
the native neutral turns an explicit value-free response request while
retaining the original five turns, direct grants and strict model check.

Ada-to-Bob fresh request
`8a2330dcda38b6d92312adc8348b016a954cfe7d31e6a15ed8fde83b39d39f9e`
and response
`e784f7445ccd7f9d9a25f969fac68b668632958bc65b1ede066c162f1a9ffe0d`
are recorded for the retry on the same installed wheel and asset.

On the clean `5f0990f6` checkout, Unit Test Shard 5 passed 1,106 tests
and the sandbox denied the one test's loopback socket bind. That same
registered Pi preference test passed in 25.12 s when rerun with local
socket access. The full test inventory passed across those two executions.

### Installed Semantic Replacement Startup

The stock console entry point previously had no way to construct the
historical target for a semantic replacement. The new operator option reads
the original signed deployment from separate private media, authenticates it
against the archive signer and exact archive coordinates, and resolves only
the installed historical verifier. The live seal, original receipt, graph
prefix and independent successor writer remain mandatory. The recovered
writer builds its own current execution authority. A focused test verifies
that historical replay accepts the correct expired original deployment and
denies a wrong signer, a grant envelope and substituted package.

The first isolated installed worker rehearsal reached readiness and
authenticated the signed due-queue entry. Its canonical provider
construction then failed before writing with
`capability initial freshness authority is unavailable`. Directly
invoking the worker against the exact saved installed fixture reproduced
the failure. It attempts to initialize a live capability monitor for the
replacement deployment against historical protected state. The remaining
fix reused the authenticated successor writer. It omitted two unrelated
initialization actions in the active recovered deterministic composition.
The direct replay on a clone of the same installed fixture committed
the queued assertion. A rebuilt stock-operator rehearsal still needs
to pass the assertion, correction, interruption and revocation together.

With separate producer, reopened recipient and fresh recipient chats,
OpenClaw delivered the same exact preference selector and one protected
value in all four Qwen 3B checkpoints. Ordinary model context lacked
both values. The paired model response is still unqualified. Both mint
responses affirmed the correct value, while the peach reopened model
wrongly denied the value in the protected block. The request and response
bodies and distinct visible reply witnesses are retained in the test run.

On `b1bccca5`, the OpenClaw preference run used wheel
`8ffa09fd2444626e3e866b8a67637960cfce36b0b0804dd6cba745165426cd7d`,
the same OpenClaw archive and locally verified Qwen 2.5 7B digest
`845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`.
Both fresh replies passed. Both reopened inputs isolated the true value,
while Qwen continued unrelated older calibration tasks in its reply.
The scorer remained fixed for the run. The stock adapter now gives
static guidance for the exact preference selector when authenticated
data is present. All 13 host transport checks passed on that change.

| Chat | Result | Model request SHA-256 | Model response SHA-256 |
| --- | --- | --- | --- |
| Mint reopened | Reply failed | `af1bb32001ecb0d39de93f16f1de9dc324cce72e0f0a311e7b3e7e45397fc765` | `3509896ac7e78ef18f146860df44c557817b82d49107122fee9b81a800c8cf94` |
| Mint fresh | Passed | `3f64fd687e889cf41a291e46585a1959b7fa4cc36cc16cecb2003f3b096b4121` | `4683e355f5f30cc83d9986f4ea1e56473bf91978fbfbd6d4a391899bcbf8518c` |
| Peach reopened | Reply failed | `27937f7bd326117dfba3c5d571d076ac686f4f9a2537d8151ce019f6b0512c78` | `03451a8088813a7a22340d48a8bcb17bb7e4d69563cd816706475a02ad7d51fb` |
| Peach fresh | Passed | `a2f980876451acc4d99f033dc4663da838095bc65bf54ebd1588bff0a2b81e2e` | `8e4b89ffef7dc69c0e61d2a59a85174c468bc6da252fe3cd813bd31f6d47a244` |

The next guided OpenClaw run passed all four preference checkpoints and ten
value-free native controls on `bf790d03`, wheel
`aeed07b24e5ace1a88e0ddc5b6f333ad8d6074076655a13d88fb8d9c7acaf38d`
and OpenClaw asset
`ded5d598b846cdcb70cc73f64e575a562186dab2ff4c42ce56bf4dcfa9ad40bd`.
The test used the same pinned 7B model, present-day responses from real
native turns, a separate signed producer, and distinct authorized recipient
chats. The exact same user selector produced mint and peach when paired
with their respective confirmed evidence. Neither value appeared elsewhere
in either model request. The test independently matched the model completion
to the host-visible reply. The deterministic scorer was frozen before all
four checkpoints.

| Chat | Model request SHA-256 | Model response SHA-256 |
| --- | --- | --- |
| Mint reopened | `fee2e2c5fa3b8e350ea5f364f55ec3b0cf9966dca6155c366fb47af9e4d5e3e8` | `53be8e553d9392734a54022702982bdd8ab81359df6e5ad60a56a004218d0802` |
| Mint fresh | `696cfaf90ad14b6deacd579f8ad7b0bcdb1226fe87dcd46ba75990f0e757761b` | `ff8ffe7076d1dafc49699a352ebeffaac0e985a400074e986d3efc299048f689` |
| Peach reopened | `fd6b652e746e43c6cff2ff3eafc1739ef58254f2d198dde4d9655e0e0e3b2b9b` | `43b7469bbe87963024be321454185942e9fc8bdf7910585e0a1148af57db2223` |
| Peach fresh | `6cc381666655383b2bf0700ff4dbba23187e35a4da24239f214a0b23c4417522` | `fa8deb3dc5004a1808e3a6740b950d5dc2b278f107df788aca4b13df2ca35d89` |

### Registered Primary And Replacement Evidence

The primary path now binds the original canonical writer and its installed
activation to the independently retained seal. The processor still needs a
separate grant for the enrolled task, source and local producer. Raw capture
and read release retain their existing authority checks. The exact provider
inventory is compared for native processing and inside its semantic writes.

The installed primary wheel
`7a221be87a3584a501ee88d029e2e3e01ff95f5bdaca60288401a98feae764d1`
passed three tests in 83.12 s. It committed the signed assertion and
correction, restarted against the original writer, held pre-grant work,
and enforced independent process and canonical source revocations.
Protected provider authority remained unchanged. This freeze preceded the
later narrowing of provider inventory scans on the primary raw read path.

The clean `b1bccca5` wheel started the stock replacement operator and
passed the full installed worker rehearsal in 594.08 s. It drained the
signed assertion, committed the correction, recovered its lost
acknowledgement with an identical publication, and held later queued work
after canonical source revocation. Older-memory suppression, archived
credential denial and the separate reader's current scope also passed.
A separate
interrupted exact installed fixture still reproduces a retry failure before
terminal completion. The prepared source bytes match. Rebuilding the
provider changes only the Bootstrap release evidence timestamp and its
authority pin. The prepared publication owner correctly rejects the
changed evidence instead of overwriting its immutable row.
Reattaching the retained release evidence under a live deployment and the
same full operation fence let the saved interrupted operation reach its
canonical terminal. Primary replay also needed to accept its own
lease-free, effect-free retained native proposal when reopening. The
existing drain checks for retiring writers remain in force. The rebuilt
installed wheel
`55fe089860b2777f19af3fade846d749790c2f66efe719135b825aa5a2a77c9e`
passed six tests in 77.04 s. It reopened the exact interrupted operation,
kept the prepared row byte-identical, and committed once under active
custody. The same test passed correction and source and process
revocation afterward.

The later exact `d11e96a2` OpenClaw older-archive rehearsal passed in
224.88 s on wheel
`8cee4ccc8708b390142a3b88fe862c4fa1c0186ef1347c8b6c84a817f467bebc`.
Qwen 7B received the single surviving fact, excluded the suppressed
claim, and its rendered answer matched the actual host reply. The
independently authorized socket then denied stale, archived and revoked
access after reopening.

| Protected request SHA-256 | Model response SHA-256 | Host-visible reply SHA-256 |
| --- | --- | --- |
| `9aa2428f01496d15210944190e4014aa2c7c18e4fc006b6618d394fb2a742d36` | `157584e364766d337d2825e046ad80fa7af629af1f115d1550b36e180cded598` | `3b0bfcd59755e40a653f8fdfd967481d8d85949bcb2fe7b55c83e19552b3a7ff` |

Stock historical receipt issuance and subsequent use passed in 190.52 s
on the installed issuer wheel
`a598f03531f68b79862dd89fb2c6d93935785b463262bd18ba41ffefc16d4b31`.
The original owner issued the signed receipt before retirement using the
independent issuer. The receipt carried through stage, seal, activation
and the native socket recovery checks.

Independent review reproduced a distinct pre-spool crash window on
`d11e96a2`. The raw publication survived without future processing
permission. After an operator enrolled processing and the host retried
the same original delivery, the worker committed a newly eligible fact.
The exact failpoint is between the first raw publication and the signed
spool admission. The original pre-grant source must retain its earlier
eligibility decision through that interruption.

## Release Closure Continuation

The continuation started at `15781dd49eee9c2db4d4c4cd74a46d137b2ac91a`
on `codex/durable-delivery-implementation`. PostgreSQL design commit
`166bf525` remains in its ancestry. The benchmark design edit and the
untracked review and PostgreSQL artifacts are outside this operation.
The v8 defaults remain unchanged. The broader golden set, production
signing, cloud provisioning and publication are outside this closure.

| Slice | Scoped commit | Evidence |
| --- | --- | --- |
| Pre-spool eligibility | `270b3d73` | The original handoff reported 16 focused source cases and a separate registered-primary crash rehearsal. The resumed working snapshot based on `15781dd4` passed 9 focused source cases in 247.82 s across automatic processing, registered primary processing and retained processing prospects. A pre-grant delivery keeps its original eligibility through retry. The positive arm resumes an eligible delivery without rewriting the retained source. |
| Post-normalization lease | `16bd399e` | The prior installed rehearsal used wheel SHA-256 `e8f16da54ad643127b31aac362bfc8a8ee714fdb0a0049879e3fef6d9e39e26e`. The resumed source check also passed the normalized interruption case. Recovery waits through the live lease and reuses the retained normalization after expiry. |
| Populated rollback | `93714e41` | Installed rollback passed in 239.22 s on wheel SHA-256 `a791385bb1e743d500ead520fae42e2ad9e0ab5800e081500f89844618a386f8` built from a `15781dd4` snapshot. The fixture and socket-helper hashes match this commit. The interrupted destination remained unpublished, abort preserved the old independent anchor, and the retried replacement kept the later revocation and suppression. Log: `/private/tmp/memorii-native-rollback-installed.2kMwEi5E/rollback.log`. |

The earlier Benchmark Contract result remains 312 passes at `b1bccca5`.
The Unit Test Shard 5 result remains 1,106 sandboxed passes plus its
separately rerun loopback case at `5f0990f6`. The earlier model and
recovery witnesses retain their original wheel and asset identities.

Stock semantic cutover commit `4a2236af` passed the installed
`test_stock_operator_issues_receipt_and_activates_semantic_replacement`
rehearsal in 176.02 s on Python 3.12.16. The wheel SHA-256 was
`39409901d39f9ff83d142ac6cac204efc13c5fc736e454d9205b7185658ed18f`.
It was built from `93714e41` with the source and fixture patch
`0a48e29eae97a3a16e29f9080b04de9b510d46137d3fcdba6f50ac319bf6b5c8`
committed in `4a2236af`, which also includes the operator documentation.
The original run reached seal and exposed an incorrect test assertion about
the anchor fields. The corrected command-only positive path issued the
receipt, planned, staged, sealed and activated the exact read-only successor.
The signed publication matched the independently retained seal. The corrected
sandboxed run reached the recovered listener and its loopback bind returned
`PermissionError: [Errno 1] Operation not permitted`. The same installed
test passed with local socket access, including both native receivers,
archived credential denial and suppression. Log:
`/private/tmp/memorii-drev-stock-semantic.cPB7ErBH/stock-loopback.log`.

The pre-normalization cutoff has two owners. Active writer reopen rejects a
retained structured control with a lease unless it can join an eligible
pre-graph recovery state. The Bootstrap probe also denies an expired
operation lease even when its exact claim is expired and remains coupled to
that control. The recovery candidate validates the retained ready snapshot,
source and handoff and replaces the old claim and lease in one conditional
publication. It keeps the original operation and ready generation. The
lease recovery count, ownership epoch and control revision advance once.
Commit `379c9843` passed all ten focused source checks in 254.24 s,
including interruptions before handoff, after claim and after
normalization. The claim test observes the same signed store snapshot
before expiry, one new nonce and lease token after expiry, rejection of
the former claimant, and one committed fact and correction. The first
experiment exposed a renewal failure if the rebuilding process has a
different default duration. Renewal now preserves the retained lease
interval. The targeted independent correctness review found no P1/P2 in
the coupled write. It identified separate concurrent-reclaimer and
charged provider-attempt evidence gaps. The registered local producer
uses its direct proposal and does not charge a remote provider attempt.

The clean `379c984375afd1d41f4030641d318857bfdbb61f` archive produced
wheel SHA-256 `2aaef6ba211e5fac87fa23ffda62127268997fab63fb7c623a5d7bc7a00ab400`.
The ten checks also passed against installed imports in 260.11 s.
The evidence log is
`/private/tmp/memorii-drev-candidate.ahw2qDn2/claim-installed.log`
with SHA-256 `b1ace8cd785bfc1f53d312e6be0be2550e88f6c7017a43fd5869a370cc4b0f39`.
The matching manifest SHA-256 is
`6e80b7dede0d2f538a9a42b055475439596b73a6e06e414ed4b3da88589d72e4`.
Pi 1.7.0 asset SHA-256 is
`67fc8658b8ab32c34980d4755cc916122d199c8c72394844aa8e7cb9cec05615`.
OpenClaw 2026.11.10 asset SHA-256 is
`ded5d598b846cdcb70cc73f64e575a562186dab2ff4c42ce56bf4dcfa9ad40bd`.

The [capture replay investigation](debug-native-capture-replay.plan.md)
reproduced a false 403 around the release of an exact duplicate receipt.
`27d22858` classifies ordinary publication advancement with identical
authority as retryable and leaves the prior authority checks in place.
All 11 socket checks passed. The real host driver now waits for the
automatic worker's exact-generation queue to settle before it treats an
assertion or correction as complete.

### Frozen Native Journey Candidate

The single frozen source archive is
`27d22858ccfcb5d6adc88a0431d2cd9904912fdc`. Its wheel SHA-256 is
`60049e0985dcb2f890a29e56ca2827316382541b5706f0949482edaf77768256`.
The asset manifest SHA-256 is
`b0162319c4118aa400722aec859aea647f3ead42be68f04496f2c177d32a7a23`.
The Pi and OpenClaw archives match the prior hashes recorded above.
The candidate, drivers, hashes and serial model runs are staged at
`/private/tmp/memorii-drev-frozen.agFGSeFI`. The planned matrix runs both
corrected ownership arms on each host, paired confirmed preferences on
each host, and the older-archive suppression and revocation journey on
each host. The pinned prior Pi 1.5B and OpenClaw 7B model digests are
checked against the local inference endpoint before each run.

## Frozen Native Journey Results

All eight journeys have a pass on the exact `27d22858` product bytes.
Five passed in the original serial matrix. The reverse OpenClaw
correction passed with the bounded test-only replay change. Both
paired preference reruns passed with the same pinned models and scoring.
The [capture replay](debug-native-capture-replay.plan.md) and [paired
preferences](debug-native-preference-outcomes.plan.md) packets retain the
artifact, test driver, failed attempt and pass identities. These local
rehearsals do not establish qualification of a later candidate.

The current Benchmark Contracts selection on Python 3.12.16 passed 302
checks and failed the existing private-import architecture assertion. The
focused rerun reported five private helpers imported by the registered
claim-lease proof in `writer_admission.py` from `atomic_store.py`. This is
a determinate module-ownership correction introduced after prior passing
Benchmark Contract evidence. Use one typed canonical validation entry point
while retaining exact prepared bytes and authority checks. The original
architecture assertion and registered primary claim/replay cases must pass
on the corrected revision.

The coupled proof now has one typed validation entry point in `atomic_store.py`.
The body matches the baseline AST. The independent local checkout verification
passed 35 architecture checks, all 303 contract checks and the 9 source
fingerprint checks, plus 17 registered claim-lease and replay regressions.
Scoped Ruff and Pyright passed. The package proof records the new wheel
separately from the original `27d22858` native model run artifacts.
The [integrated local checkpoint](../v8-release-readiness/milestones/release-qualification.plan.md#integrated-local-checkpoint)
also records a passing installed claim-reclamation replay on the rebuilt wheel.

## Next Action

After the stock Hermes and runtime bounds are ready, select the integrated
release candidate and verify the native continuity matrix on its exact artifacts.

# Memorii v8 first-release acceptance plan

Delivery fidelity is Level 3. This is the decision and sequencing plan for the
existing [release implementation](implementation.plan.md). The [approved release
design](../../design/v8_release_readiness.md), [durable storage contract](../../design/durable_execution_and_solver_runtime.md)
and [verification matrix](validation.md) govern product behavior and individual
tests. The planning baseline is `30bf19f8`. Existing evidence attaches to the
revision and artifacts that produced it.

## Release scope

- Ship the default-v8 Python wheel and separately versioned, digest-bound Pi
  and OpenClaw host assets. Qualify the governed installed Hermes memory profiles,
  exact SDK tarball, retained model assets and validation images by digest.
  Docker is a validation environment. Before building, list the advertised
  platforms, host pins, profiles, and publication membership in the release
  manifest.
- The Pi and OpenClaw first-run journey starts from a verified download and a clean home.
  The operator initializes v8, enrolls one credential for an exact task and
  source, captures a turn, restarts, recalls it, backs up, restores, and can
  revoke the enrollment. The runbook covers readiness, diagnostics, holds,
  credential rotation, forget, replacement-host recovery and rollback. Use
  the installed operator and host entrypoints throughout.
- On 2026-11-30 the release owner deferred stock managed Hermes task continuity
  from v8. Record that limit in the final support manifest and release notes.
  Keep the pinned local Hermes provider for completed-turn memory, authorized
  semantic and catalog recall, and recall after restart. Pi and OpenClaw are
  the v8 hosts for managed task enrollment and signed resume.
- Retain exact integrity checks, the 11-second startup p95 budget, and full
  verification for exact ontology recall. Defer its approved speedup and
  the comparative agent-benefit benchmark. Keep the existing required
  live component certification for the exact candidate.
- Treat the prior 47.36 ms Linux result as an accepted exception for the
  measured `f2b1e25a` wheel. Use the governing thresholds for the next wheel.
  Any new exception, or any change to an advertised host, recovery promise
  or supported profile, requires an explicit release-owner decision.

## Gate ledger

The [32e50782 qualification record](candidate-32e50782-qualification.plan.md)
tracks the first scoped candidate. It confirmed the retained Hermes consent
renewal P2 and the missing production composition in the live certification
entrypoint. The credential-free PR gate correction is tracked separately in
the [storage debugging record](pr-gate-recovery.plan.md).

| Gate and owner | Current evidence | Required result on the release candidate |
| --- | --- | --- |
| **Recovery and authority** · storage, semantic writer and governance owners | On `4e8bebc7`, installed tests restored catalog consent and reconstructed the archived graph exactly. The original verifier validated the historical checkpoint and absence of that verifier denied verification. Native replacement paths have local proof. Registered provider serving stays gated. | Restore on an isolated clean host using an older archive and current independent custody. Verify historical checkpoint signatures and ledger closure, bind a new serving writer to the latest sealed authority and restored graph, and seal semantic suppression with graph, reference, projection, checkpoint and ledger effects together. Use the installed serving paths to prove recall of unaffected data, denial of revoked or suppressed data, and fresh credentials. Prove refusal on missing proof or stale credentials, recovery across interruption, and rollback before cutover or forward reconciliation after it. |
| **Installed operator and host journeys** · operator and adapter owners | `4e8bebc7` passed 216 durable and 104 focused macOS wheel tests, including native recovery and installed ontology. Earlier real Pi/OpenClaw callbacks ran in Linux ARM64 validation containers on `ac10d5a1`. The two Hermes hosted gates passed at `facc83c4`. | From the same wheel and pinned assets, run the clean-install journey on each advertised host/OS pair using real callbacks. Pi/OpenClaw use the installed foreground operator, signed intake and drain, task/solver resume and socket revocation at response release. Qualify Hermes completed-turn capture, protected memory and catalog recall, no-key and advertised model bindings, and authorized recall after restart. Verify exact source denial and content-free diagnostics across supported roots. Collect the applicable native host results. |
| **Bounded runtime and native capacity** · storage and adapter performance owners | Earlier balanced and concentrated native runs used `f2b1e25a`. Exact-recall acceleration is deferred. Final host hook and catalog browse/inspection bound evidence is open. | Run both workloads on dedicated native Linux and macOS SSD against the same wheel. The governing p95 limits are 11 s verified acquisition, 250 ms warm state, 500 ms durable no-model commit, 5 s validated checkpoint resume and 5 s exclusive backup pause. Run the governing host hook and catalog browse/inspection grids with fixed authorized scope, unrelated history and contention. Retain raw samples and failure accounting. Keep staged-upgrade and exact-recall results distinct. |
| **CI, security and live component** · release engineering, security and certification owners | [PR #126](https://github.com/nrag/Memorii/pull/126) is a draft. [PR Gates for `facc83c4`](https://github.com/nrag/Memorii/actions/runs/46478510844) failed. Static Analysis reported one Ruff import-sort error. Durable Storage Integration was cancelled at the 30-minute job limit. The Unit Tests aggregate failed and Benchmark Contracts passed. The local import correction still needs hosted verification. | Required CI and PR gates pass, including static, unit, storage/runtime, package, host, Benchmark Contracts and CodeQL. Investigate the cancelled storage run and verify the complete suite, including the replacement case interrupted during cancellation. Scan exact supported dependency, SDK, host and model asset closures. Every unresolved High or Critical finding needs a specific disposition and owner. Verify private storage, secret handling and logging regressions. Run the required live component workflow and retain the provider/prompt manifest and validated `LiveGateSummary` on the exact reviewed SHA. |
| **Long-running release evaluation** · evaluation and host owners | Exact-candidate evidence for the approved personas and continuity matrix is open. | Qualify semantic memory use on the supported Hermes profiles and the required same-chat and fresh authorized chat continuity variants on Pi and OpenClaw. Preserve the exact-candidate evidence and P1/P2 release rule in the [evaluation design](../../design/long_running_release_evaluation.md). |
| **Artifact and operator approval** · release signer and independent reviewers | Earlier archives and reports are supporting evidence. Final signing, clean-consumer verification and whole-branch approval are open. | Bind the wheel, host assets, SDK tarball, retained model assets and validation images by digest. Supply the support matrix, runbook, release notes, SBOM, provenance and signed manifest. A clean consumer verifies signatures and installs those bytes. Reconcile independent spec, correctness and test review across the whole candidate. The release owner accepts the assembled evidence and authorizes publication. |

The [managed recovery packet](milestones/managed-recovery.plan.md#sealed-writer-and-semantic-suppression)
records the signed keyless replay, writer succession and governance append
on an installed read-only cutover. Exact-candidate evidence for scoped recall,
active harness serving and the full qualification remains on the same gate.

The recovery gate covers live authority changes as well as replacement.
Exercise each [registered authority participant](validation.md#authority-mutations-and-durable-contracts)
through its installed pending/effect/seal path, including partial writes and
retry. Cover credential rotation, read and command grants, source release,
forget, supported erasure, mode/trust/selection and provider/catalog/writer
changes. Verify ordinary writes preserve protected authority, listeners
restart after seal advancement, and live custody latency is measured.

## Execution sequence

1. **Close the product gates as one implementation batch.** Finish the provider
   path end to end before treating recovery as complete. The semantic writer
   and governance owners design and implement the historical verification and
   successor contract and the activated-ledger suppression commit in parallel
   where ownership permits. Integrate on one older-archive rehearsal with
   an unavailable original host, a retained valid historical verifier, fresh
   credentials, both retained and revoked graph facts, interruption and
   recovery. Missing historical proof remains a maintenance case. In parallel,
   close any installed host, operator, bounded path, packaging and security
   gaps exposed by preflight. Use focused checks during implementation and
   reconcile findings within the batch. Provisioning a paid runner, publishing
   externally, or accepting a scope change is a separate authorization.
2. **Freeze one candidate and qualify it.** Record the clean commit and tree,
   merge-check identity where applicable, artifact hashes, support matrix,
   dependency locks, test lane owners, and access to native runners, live
   certification and the release signer. Run deterministic/host, security,
   native capacity and live component lanes in parallel. Run the installed
   recovery rehearsal and independent whole-branch review on the same
   candidate. Sign the frozen artifacts and manifest in private staging and
   verify those exact bytes from a clean consumer. Use one ledger with a
   result, exact evidence link, responsible owner and remaining blocker for
   every gate. Earlier runs guide triage.
3. **Make one release decision.** Bring the release owner a consolidated
   pass/fail report bound to the reviewed revision and tested merge identity.
   Record review dispositions, `remaining_validated_p1_p2: []`, and review
   the whole changed surface. Any mandatory gate with failed, missing or mismatched
   evidence means hold. If a change is needed, group confirmed fixes before
   refreezing. Re-run SHA-bound gates on the new candidate and requalify any
   changed artifacts on the applicable lanes. Carry forward evidence only
   where the governing gate permits it and the exact required identities
   match. Before publication, recheck the release commit, tree, and artifact
   hashes against the approved ledger. Publish the previously verified
   signed bytes and check a clean install from the published
   source. A failed post-publish check triggers the rehearsed stop and
   recovery path.

## Current decision and next action

**Hold.** The [native continuity WorkPlan](../native-host-memory-continuity/implementation.plan.md#frozen-native-journey-results)
records a pass for all eight local journeys on the frozen `27d22858`
product bytes, with the failed attempts and test driver changes retained.
The stock managed Hermes P2 remains valid for the deferred workflow. The
approved v8 scope can proceed through qualification. Resolve the baseline
Ruff and storage-suite issues, freeze a candidate with the revised support
manifest, and obtain green hosted Static Analysis, Durable Storage and Unit
Tests aggregate results on that revision. Run sustained custody and
replacement recovery, native SSD and installed host qualification, security
and provenance, live component and
long-running evaluation, and independent review against that candidate. Bring
the signer in after the pre-signing gates pass, then verify the signed bytes
in a clean consumer before publication.

The release owner selected `gpt-5.4-nano` for the live component gate.
The GitHub Actions repository variable was set and verified. The existing
`OPENAI_API_KEY` secret name is configured. Live evaluation still requires
the exact frozen revision. The release owner will create the production
signer after reviewing the other gates. Stage the signing and
signature-verified consumer step after that review.

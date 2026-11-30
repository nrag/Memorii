# First-release blocker remediation

This Level 3 implementation WorkPlan follows the [release design](../../design/v8_release_readiness.md) and the [independent PR review](pr-review.plan.md). Baseline is `543a2dc2` on `codex/durable-delivery-implementation`. The owner requested remediation for the full release. Runtime, custody, artifact signing, and published support promises remain governed by the release design.

| Order | Deliverable | Acceptance and owner |
| --- | --- | --- |
| 1 | Registered primary serving | The live custody owner proves the same signed active state, independent seal, registration, publication lineage, spool binding, grants and suppression at startup, intake and response release. A replacement marker must match retained signed history wherever one exists. Test fresh primary, restarted primary, replacement, and stale or missing authority in installed native paths. |
| 2 | Registered backup and recovery operator | The backup owner pins an exact read-only data snapshot and the custody owner verifies and refreshes its recoverability before success. Use the existing lock hierarchy and prove interruption and retry. Expose historical receipt issuer setup, receipt issuance and scoped managed drain through installed commands. Cover backup, subsequent revocation, replacement, and rollback in one rehearsal. |
| 3 | Hermes and sustained custody | Ship a managed Hermes launch configuration and prove fresh and replacement callbacks. Measure ordinary signed suffix growth, provide an operator-visible renewal path, and verify revocation across rollover. |
| 3a | Native committed memory continuity | Close [DREV-001](../native-host-memory-continuity/implementation.plan.md) on both installed native hosts. Require paired model-input and answer witnesses, governed automatic processing, independently confirmed preferences, and registered custody and recovery. |
| 4 | Runtime and reference qualification | Run native host and catalog grids with unrelated history and contention. Address observed unbounded scans without weakening integrity. Qualify the final artifact on both native SSD workloads against the 11 s target or obtain explicit revision-bound disposition. |
| 5 | Release candidate approval | Run the final hosted, installed, native, security and live component gates. Record support and provenance, sign the manifest and assets, and verify clean consumer installation. Live certification requires the approved model ID. Signing requires the approved project identity. |

Use the same branch and preserve unrelated work. Fresh format remains v8. Measure the tested merge and the wheel separately. Previous measurements are evidence for their recorded artifact only. `MEMORII_LLM_MODEL` is set to the approved `gpt-5.4-nano`. The owner will create the signer after reviewing the other gates.

The [native continuity WorkPlan](../native-host-memory-continuity/implementation.plan.md#frozen-native-journey-results) records the passing local matrix and the artifact-bound follow-up. The next action is to close the stock managed Hermes contract and the current installed runtime bounds before freezing the release candidate.

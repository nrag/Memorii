# Installed host recovery remediation

- Work type: implementation
- Delivery fidelity: Level 3, first production rollout
- Coordinator: Codex
- Status: drain remediation verified locally; stock managed Hermes deferred from v8 by the release owner on 2026-11-30
- Baseline: `facc83c4f62f2ad5ba6a2e47918b52f40c938dbc`
- Related work: [cohort findings](pr-review-facc83c4.plan.md), [v8 implementation](implementation.plan.md), [managed Hermes design](../managed-hermes-launch/design.plan.md)
- Workspace: Preserve the existing unrelated memory accumulation benchmark edit and unrelated untracked work.

## Required behavior

- The installed managed drain accepts the same exact historical authentication inputs as the installed operator for a semantic replacement. It verifies before opening or changing the selected spool. A primary with no historical replay continues to drain. Existing receipt, authority, retry and generation checks apply.
- A stock pinned Hermes operator journey provisions a registered managed v8 root and one exact task and host session before launch. Stock callbacks use the selected custody and current task authority to checkpoint and resume after restart. No implicit task creation or synthetic callback delivery identity is permitted.

## Customer impact

Managed enrollment is the installation owner's durable grant to an exact
Hermes session for a specific Memorii task. An enrolled session should see the
task's verified state and next step, save a durable checkpoint before Hermes
summarizes conversation history, and reopen the same authorized task after
restart or a supported restore. Today a fresh stock launch cannot open the
registered writer through the installed path. The stock checkpoint callback
also cannot associate each attempt and retry with the exact admitted task.
Ordinary Hermes conversation memory and local semantic recall have a separate
product path.

Memorii owns the installed provisioning and enrollment, registered writer
selection, and signed checkpoint and resume workflow. Hermes owns whether a
session can accept work after provider authorization fails and which session
and operation evidence the callback carries. Both sides need to satisfy the
contract. The pinned host identifies the exact callbacks and behavior used
during qualification. The pin can move to a verified compatible build before
the release.

Operators can use the installed Pi or OpenClaw workflow for the currently
supported signed native resume and observation operations. A trusted embedded
Hermes host can provide a verified recovery deployment for semantic recall as
documented in the deployment runbook. It has no equivalent stock Hermes task
checkpoint and resume workflow. The release owner can keep the managed Hermes
requirement by qualifying a compatible host change, or explicitly defer the
managed Hermes workflow from v8.

## Owners and proof

| Surface | Existing owner | Proof |
| --- | --- | --- |
| Managed drain | `runtime_consume`, installed operator historical decoder, `LiveRecoveryAuthority`, managed spool | Installed-process replacement drain with reconstructed replay, early failure for missing or wrong retained media, and preserved primary behavior |
| Registered stock Hermes | Local profile owner, Hermes factory and provider, sealed recovery and host enrollment, typed runtime and checkpoint owners | Pinned host launch, exact enrollment and authenticated stock callback, verified checkpoint and restart |

The governing release and durable runtime designs require both paths. The
specific Hermes launcher transport, staged first-write reservation, and stable
compression delivery coordinate are still proposed in the linked design. A
production implementation may use only an established, evidence-backed input
contract. The existing focused proof of stock `sync_turn` and historical
recovery does not establish task checkpointing.

## Delegation and evidence

The drain is a disjoint write lane. Hermes runtime and pinned-host feasibility
mapping are separate read lanes. The coordinator owns reconciliation, shared
package pins, and the delta review freeze.

The drain now reuses the operator's historical replay option and decoder with
one file variant per invocation. Owner and selected replacement validation
precede opening the spool. The native path exercises a queued delivery and the
Hermes path exercises retained profile authentication against a sealed writer.
The production call path starts at the installed `memorii-consume` console
script, then runs managed argument and owner checks, the historical replay
loader, `LiveRecoveryAuthority.acquire`, the selected managed spool, and the
existing scoped command dispatcher and receipt transaction. The installed
operator uses the same bounded file decoder and replacement-marker selector.

The pinned Hermes release catches provider initialization failures and resumes
the stock host lifecycle. Its resume argument also supports aliases and its
pre-compression hook does not pass an independent compaction operation ID.
The provisional launcher spiked during this operation was withdrawn. Its
successful foreground exit came too late to guarantee that the selected
provider authenticated before the host accepted work. The governing draft
requires the installed launcher to enforce exact-session admission, plus a
stable checkpoint coordinate and current membership. A supported host or
release scope decision is required for this lane.

On 2026-11-30 the latest upstream stable release was
[Hermes Agent v0.23.5](https://github.com/NousResearch/hermes-agent/releases/tag/v0.23.5)
at `a428f5344f777ccafe389c79d5b09384abef1437`. Its stock
[startup path](https://github.com/NousResearch/hermes-agent/blob/v0.23.5/agent/agent_init.py#L1110-L1136)
continues when the external provider is unavailable. Its
[provider checkpoint dispatch](https://github.com/NousResearch/hermes-agent/blob/v0.23.5/agent/memory_manager.py#L671-L715)
still sends messages and the required-checkpoint flag. The internal
[compression attempt ID](https://github.com/NousResearch/hermes-agent/blob/v0.23.5/agent/conversation_compression.py#L3643-L3668)
is generated for each attempt and is not exposed to the provider as a stable
retry identifier. The newer release does not clear this requirement and the
qualification pin stays on the tested baseline.

The [independent delta review](pr-review-installed-drain.plan.md) covered the
three CLI modules, selected regressions, deployment instructions, and the
exact frozen source and installed wheel payloads. The drain package verifiers
found no new P1/P2. This evidence leaves the separate stock Hermes P2 open.

## Next action

Carry the locally verified drain into the final candidate. The retained
Hermes memory path and the remaining release gates are tracked in the
[first-release plan](first-release.plan.md). The stock managed Hermes P2
remains open in the deferred host design.

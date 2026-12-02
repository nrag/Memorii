# Governed source outcome lookup

- Work type: implementation
- Delivery fidelity: Level 3, first production rollout
- Status: active
- Coordinator: Codex
- Last updated: 2026-12-01
- Parent design: [governed live certification](governed-live-certification-design.plan.md)
- Source baseline: `a3d18a5f343bbb1878ef9f88e5d71c74ba9e9a0c`

## Objective and production binding

Expose an installed, approved Bootstrap V3 source's current pending or fully
committed outcome through the existing Hermes authenticated lookup. The host
holds the current consent lease, the lookup authorizes the indexed delivery
and required scopes, and a JSONL read snapshot joins the retained admission,
profile, and V3 ledger. Keep the v1 provider wire shape and the legacy reader.
An unavailable or inconsistent result must be content-free. Approval of this
bounded lookup does not close directory intake or live certification.

## State and verification

- The detached prototype established that the ordinary governed submit reaches
  an exact V3 terminal, that the installed reader sees a pending operation
  before the terminal CAS, and that a read performs no durable writes. Earlier
  focused review required the host consent fence, suppression before result
  access and again at release, and exact profile evidence. A second review
  found missing positive evidence for the pending case and the retained
  signed-release join. Require an actual in-flight operation control for the
  V3 pending response and reuse the installed profile's verification digest.
- Production entrypoint: `HermesMemoryProvider.lookup_semantic_ingestion_outcome`
  through the installed service, opaque ingress, host reader callback,
  `GovernedSourceAdmissionService.lookup`, and the canonical public V3
  terminal reload and ledger verification.
- Run the public installed adapter through an ordinary source submission with
  a deterministic provider client. Require authorized pending and terminal
  states, exact source and result digest, denial under a different session's
  scope, and stable durable revision across the reads. Also run the existing
  source admission, runtime, and authority contract checks.
- Preserve the working tree's clock fix and the user's accumulation benchmark
  changes. The local full Durable Storage suite will run on the final frozen
  candidate before the next push.

## Next action

Use this installed lookup proof as the JSONL prerequisite for the framework-neutral
governed checkpoint. Decide the supported representation for verified
noncommitting outcomes before using it for benchmark accounting.

## Combined local verification

- The repository regression loads the installed `memorii.hermes.provider_service`
  entrypoint. One ordinary admitted assertion reaches the real pending state,
  commits, and returns its exact admitted source and canonical terminal digest.
  Foreign and suppressed requests are unavailable. The read leaves the
  write revision unchanged and issues no additional provider calls.
- The wheel built from the exact working source delta over `a3d18a5f`
  passed 93 tests with warnings treated as errors in 85.21 seconds.
  The check verified that imports resolved under the unpacked wheel before
  exercising lookup, the checkpoint clock, source admission, and fixture
  generation. Wheel SHA-256
  `e85502b025976c34856ac1a1767f7ca666f1d4f7caecf3b3e28bcd7f747da465`.
  [Installed proof log](/private/tmp/memorii-governed-combined-_6h8zp03/verified/installed-proof.log)
- Independent review reproduced a pending result after V3 controls and
  manifests went missing, and a release when changed source metadata no
  longer matched the registered retention attestation. The lookup now uses
  surviving operation-bound terminal records to select V3 grammar, denies
  a preterminal snapshot with a terminal-only member, and verifies the
  registered retention seal and the terminal's matching attestation digest.
  Both findings were P2, changes_required, persistence and release integrity.
- The bounded proof covers the original stock JSONL admission fence. A
  surviving canonical ledger entry alone has no operation-addressed marker
  for a cheap selection check. Managed SQLite, later retained-operation
  fences, and normal V3 evidence-only terminals remain outside this lookup
  proof. The full benchmark must represent ordinary noncommit dispositions
  and distinguish them from denied or inconsistent reads.

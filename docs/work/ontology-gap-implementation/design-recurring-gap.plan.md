# Verify recurring transcript coverage

- Work type: design
- Status: accepted for the bounded local installed implementation
- Baseline: `7c2aed96` on `codex/durable-delivery-implementation`
- Related work: [gap audit and delivery order](../learned-ontology/design-gap-closure.plan.md), [implementation](implementation.plan.md)
- Governing contract: [learned ontology, Section 5](../../design/learned_ontology.md#5-learning-mechanics-and-confidence)

## Installed behavior

An enabled signed-in account can submit independent work assertions through
the native Hermes binding and the authenticated-source adapter. Both bindings
use the same retained-source validator, catalog pin, recurrence repository,
and owner status. Use a shipped deterministic local capability with zero
egress. The witness is `Person job_shadows Person`, an organization relation
for direct workplace job shadowing. An affirmative source such as
`Avery job-shadows Morgan.` supplies the ordered roles. Job shadowing does
not imply mentorship, and its identifier and phrase are absent from the
packaged catalog. Keep the existing `mentors` witness and its candidate
behavior.

The registered local observer has a new agent-neutral binding version when
its grammar changes. Its allowed forms are the whole retained assertion
`<Name> mentors <Name>.` and `<Name> job-shadows <Name>.`. Reuse the
existing bounded ASCII name grammar. The second relation requires distinct
names. Assertion offsets, the ordered roles, domain and signature are
derived independently from the retained text at validation. Reject partial
matches, attribution, questions, commands, quotes and ambiguous roles.
For this capability the same grammar supplies a closed vocabulary, with
the core validator comparing exact meaning to the catalog pinned at
retention. Use the existing observer result and publication contracts.
Persist previous observer versions verbatim. Model and arbitrary host
classification remain subject to their own evidence validation.

Both intake surfaces observe authorized retained direct user text. Native
Hermes observes capture once and applies the same rule to its supported
completed-turn admission when there is no capture. The assistant side of
either delivery contributes no gap. When authenticated origin evidence
identifies a forwarded source, use its verified origin lineage. The
mixed-host witness uses native forwarding for the verified copy and
independent generic authenticated intake for a separate origin. Generic
callers cannot declare origin identity through untrusted envelope fields.
Retain a forwarded source as ineligible for independent assertion
classification, even when it has plausible new wording. Repeated
delivery and verified copies cannot increase the count. A native
parent-linked callback without a verified receipt remains ineligible
for classification and retains its original source. Coalesce identical
original text bytes unless each separate origin is independently
verified. Use a digest of the original UTF-8 content for that comparison.
The retained artifact digest includes delivery identity on some paths
and serves the different purpose of validating the evidence reference.
Use the existing owner/agent, catalog scope and pinned version group key, with
three independent lineages in at least two sessions. Suppress duplicate and
terminal `mentors` proposals through the existing candidate owner. Publish
the second relation only as an eligible recurring gap. Check the existing
candidate service's registered signature before dispatch. Revalidate
current visibility of the contributing evidence before allowing handoff.
Its declaration, evaluation and selection belong to the later creation work.

## Recovery and status

A capability outage leaves the original source and durable unavailable
observation. Recovery requires the same observer binding, original
resolvable historical catalog pin and live authorization. An originally
pending observation with no binding can gain a separate observation under a
newly authorized capability for the same retained source and version.
Keep the pending record in history and show the bound successor as
current. First binding of pending work requires that version to still be
selected. Suppressed or differently owned sources cannot execute or appear
in status. Recover authorized pending work from the same source retention
proof as ordinary observer recovery.

Use the installed owner status on both bindings. Derive the owner from
current verified installation authority, with no request-supplied owner
or source identifiers. Project only authorized evidence for that owner
and agent from retained source authority and revocation state. Emit a
typed discovery response with group ID, catalog pin, normalized signature,
accepted independent count, separate session count and eligibility.
Exclude missing, revoked and foreign rows before deriving counts. Report
source-text-free processing outcomes and exclusion reasons for visible
observations, including unmet capability, observer outage, uncovered but
unproven assertion, already represented coverage, and duplicate lineage
where supported by recorded evidence. Unknown causes stay uncertain.
Use a single read snapshot, with no writer, replay, or model call.

Use the canonical selected catalog closure under the authenticated owner,
including an exactly verified learned overlay when selected. Resolve an
older observation against its recorded version. A delivery whose observer
claim is already held joins that exact attempt without another invocation.

Protected recall and agent exposure diagnostics do not open coverage
observations. An extraction miss for an already represented relation also
supplies no gap evidence. These layers retain their own existing diagnosis
owners. The discovery status never guesses a downstream attribution from
the transcript or exposes source text, raw source IDs or session IDs.

If ordinary fact extraction has no configured transport credential, resume
retained terminal publication and local recovery under their existing
authority. Existing activated stores verify their writer and history while
valid active extraction work can remain pending. Source retention, local
discovery and protected reads proceed without a new model invocation.
Configured extraction retains its existing recovery and cutover rules.

## Acceptance

- Submit the first work observation through one installed adapter and the
  subsequent observations through the other in the same authorized store.
  Drive two sessions, a duplicate with different delivery identity,
  and a verified forwarded copy.
  Confirm the group remains below threshold until the third independent
  lineage and does not publish a proposal or facts for job shadowing.
- Prove quotation, question, ambiguous roles, and existing catalog
  meaning contribute zero lineages. Confirm protected recall and exposure
  misses create no learning observations. Retain the installed no-key
  household bill recall as the packaged regression.
- Reopen under the same binding after an injected observer outage, then
  repeat and reopen to verify stable counts. Show pending without consent,
  recover it only after authorization, and hide unrelated or revoked
  evidence. Preserve prior observer history on a binding change.
- Keep existing `mentors` candidate and exact registered evaluation
  recovery tests. No configuration dependency on an API key.

## Review

The focused correctness and validation review identified sync-only native
ingress, the mentors-only candidate handoff, unbound recovery, and
independence without a trusted origin. The contract above resolves those
boundaries. The validation matrix names the installed and focused checks.
This design does not define a new downstream diagnostics writer or a
host-supplied classifier protocol. No external policy decision is needed
for this deterministic local binding.

# Extract separately identifiable targets of planned events

- Work ID: planned-event-target-extraction
- Work type: implementation
- Delivery fidelity: Level 1, installed direct-class verification
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Uncertain-event evaluation](uncertain-event-prompt-ab.implementation.plan.md)
- Related WorkPlans: [Schedule confirmation replay](schedule-confirmation-ab.implementation.plan.md)
- Canonical inputs: `5397b2f4`, the registered Luna graph contract, and independently authored training examples
- Expected outputs: a normal Luna request teaches planned event targets and installed tests prove source binding and version identity

## Scope and baseline

The existing registered graph contract already defines `target` from an event
to a distinct acted-on entity. Its shipped examples teach this for completed
actions. The user approved the same representation for identifiable objects
of planned actions. Preserve the event phrase as well as the separate target
mention and link. Incidental resources, actors, schedules, and action state
retain their existing semantics. The task uses open labels and does not add
an action-verb field, change graph identity, or alter persistence or Stanza
fallback behavior.

This is a small installed prompt-data change. StanzaOnlyLunaTransport loads
the registered graph contract and production demonstrations before the
existing one-call dispatch. Returned proposals still use the existing
typed adapter and exact source binder. Bind the new asset to the existing
installed selection component fingerprint. A previously selected production
profile must be reselected when its prompt assets change. The historical
standing evaluation uses its separately fingerprinted persona examples.

## Verification and delegation

Cover planned event plus a concrete target in English and Spanish, exact
target direction and source evidence, existing planned state and assignment
and schedule, exclusion of a generic tool from the target graph, and
fingerprint sensitivity to the new asset. Use the same installed transport
with controlled provider responses. Include the existing frozen-standing
controlled regression. Live validation and scoring are subsequent work
after label review. The sealed test corpus and Hermes are outside this slice.

An independent training writer owns the new bilingual asset only. The
coordinator owns product request loading, the installed selection binding,
direct class tests, and evidence. Review the bounded candidate once frozen.

## Installed evidence

The ordinary one-call production request appends two demonstrations to the
original ten. The English example uses an identified valve. The Spanish
example uses a separately identified safety document. In each case the
object and event have distinct source mentions, the event's `target` points
to the object, and the state, assignment and schedule stay on the event.
Neither example assigns its incidental generic tool to the event.

The new asset is included in the installed profile component fingerprint.
Its SHA-256 is `dac28ba7fa024b9c0d94d79635a67c092cc23db738bb5361e523445b83162f97`.
The exact production demonstration-message hash changed from
`56d2ae69ba5590b59e57d0ed833da48bcd10e098633eabc99e5ae9fa52f3ea9c`
to `371257946907a7ef6c13fd005729886f3880708875a16f88acb4723417cf1c6f`.
The production system prompt and output schema were preserved. A separate
installed check reconstructed and verified all frozen standing fingerprint
fields without running that validation corpus.

67 focused tests passed with networking disabled and imports verified from
the installed wheel. These tests include the real transport path using
controlled Responses output, source binding, a change to the demonstration
asset invalidating its selected fingerprint, and existing direct class and
fallback regressions. Ruff and diff checks passed on the changed files.
An independent targeted reviewer found no actionable findings.
`remaining_validated_p1_p2: []`.

Live generalization and graph-level publication or retrieval remain outside
the direct extraction proof. This experiment used no live Luna calls,
Hermes integration, or sealed-test examples.

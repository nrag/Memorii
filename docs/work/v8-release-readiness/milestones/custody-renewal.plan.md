# Ordinary publication budget and custody renewal

Implementation milestone under [v8 release delivery](../implementation.plan.md)
and [first-release remediation](../remediation.plan.md). Delivery fidelity is
Level 3. REL-02 and REL-06 remain partial at the parent level.

## Scope and completion evidence

Expose the registered active installation's remaining ordinary publication
attempts through installed operator status. Share the control owner's signed
activation calculation with ordinary write admission. Document renewal through
the existing stopped read-only and active commands. Prove exhausted admission,
restored headroom, and preserved revocation with the installed operator and
native sidecar. The independent recovery seal and the local admission budget
have separate coordinates under the [release design](../../../design/v8_release_readiness.md#independent-authority).

- Baseline `27d22858ccfcb5d6adc88a0431d2cd9904912fdc` on
  `codex/durable-delivery-implementation`. Other work in the shared tree is
  outside this slice.
- `memorii-operator status` uses the storage administration operator. Under
  the publication fence it verifies the local registration and settled data
  head before reading the signed activation and next journal revision from
  the control owner. Ordinary writes share that calculation before preparing a
  publication. Recovery mode change continues through the existing owner and
  independent seal. Native receipt release continues through live custody.
- Change the status projection, shared budget calculation, installed regression
  and owner instructions. Keep the 4,096-entry limit and signed journal, mode,
  grant, artifact and recovery bundle formats. The new field is nullable where
  no local admission budget applies. No persisted migration or feature flag is
  required.
- Check the focused installed registered-primary, ordinary-proof and status
  tests with warnings as errors, plus scoped Ruff, Pyright and identity hygiene.
  Exercise exact exhaustion using a reduced limit while keeping the production
  limit unchanged. Report native near-limit growth measurements, installed-wheel
  identity and independent release evidence separately when available.

## Next action

Implement the shared budget and exercise stopped rollover through the installed
operator and protected native routes.

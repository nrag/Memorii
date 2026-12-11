# Design the belief world evaluation jury

- Work type: design
- Delivery fidelity: 1, synthetic development fixtures and a runnable local evaluator
- Status: focused design review complete
- Parent: [World runner](../belief-world-runner/implementation.plan.md)
- Design: [Model juries](../../design/belief_world_jury.md)
- Baseline: `extraction_evals` at `5397b2f49f72cfb5eec845d3c78bd3b5767834de` plus the existing local world runner.

The request adds broad dimensions, three different non-OpenAI judges per
dimension through OpenRouter, and separately authored and tuned judge
prompts. Existing product changes and the opening scorer are shared inputs.
The runner grades saved actual output to avoid coupling OpenRouter and
Luna credentials or dispatches. A single model grading multiple dimensions
would be cheaper but confounds dimension errors and weakens independent
prompt calibration. Jury outcomes are diagnostic and cannot override the
deterministic evidence and scope checks.

| Requirement | Evidence |
| --- | --- |
| Dimensions and independent seats | Full saved-report dry-run enumerates the cross product and validates presence of one rubric per seat. |
| No private or future evidence | Gold mutation produces identical requests. Corrupted source digest, order or cut fails before egress. |
| Judgment quality | Separate bilingual training examples and calibration cases. Verify per-seat comparison and agreement on the latter. |
| Provider failure behavior | Controlled malicious citation, wrong model, transport error and split votes remain visible without a false passing consensus. |
| Repeatability | Pin catalog and candidate bytes, model IDs, prompt hashes and calibration hashes. |

Identifiers derive from the scored behavior and provider model names.
No persisted product identity, storage transaction or CI gate changes.
The reusable CLI and local JSON report are the evaluation boundary.

## Review disposition

The specification, correctness and test reviews identified risks around
nested citations, early-update hindsight, incomplete votes, model-specific
rubrics and provisional calibration labels. The reviewed design now binds
nested citations to the delivery cursor, labels the endpoint update judgment,
defines the complete-panel rule and requires an independent reviewed holdout
for calibrated claims. Implementation and evidence are tracked separately in
the [implementation WorkPlan](implementation.plan.md).

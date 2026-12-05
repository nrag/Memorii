# Class-level extraction evaluation

- Work type: testing
- Delivery fidelity: Level 2
- Status: complete
- Related WorkPlan: production-extraction-evals.testing.plan.md

## Objective

Evaluate the production extraction classes directly against the frozen graph
labels, alongside the existing Hermes end-to-end evaluator. Provide live Luna
and network-free direct Stanza modes with entity, relationship, and citation
scores split by language.

## Evidence

The full offline class-level run completed all 50 labels. It recorded two
correct directed relationships with exact citations and three correct typed
entities. Spanish Stanza cases are explicitly unsupported by the selected
production profile. The run made zero provider calls and did not attach a
memory writer. The result artifact is
`outputs/memorii-proposer-eval-2026-12-03/results/production-extraction/class-fallback.json`.

Three focused Docker tests passed, covering the class-level Luna transport with
a controlled response and the existing end-to-end runner's live path and
failure reporting. No real Luna call was made for this validation. The
class-level input fixture constructs an English route for direct Luna tests.
The shell runner preserves the existing end-to-end command form.

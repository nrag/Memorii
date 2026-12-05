# Diagnose production extraction evaluation

- Work type: debugging
- Delivery fidelity: Level 2
- Status: active
- Related WorkPlans: class-extraction-evals.testing.plan.md, production-extraction-evals.testing.plan.md
- Candidate: bilingual extraction worktree at 592a0c26 with local uncommitted changes.
- Scope: interpret the provided production-class and Hermes results, reproduce
  discrepancies, distinguish code bugs from profile coverage and evaluation
  choices, and identify the fixes. The user requested diagnosis.

## Observed behavior

The live class run made 50 provider calls. The report recorded 16 accepted,
30 abstained, and 4 rejected responses, with 2/76 exact directed relations.
The local Stanza class run had two accepted relations, 23 withheld English
notes and 25 Spanish cases marked unsupported by the evaluation. The Hermes
live run had 18 unavailable examples before provider dispatch.

## Hypotheses

1. Strict source spans explain a large part of the exact-match gap. Test by
   comparing retained exact model spans to labels and a separately reported
   containment diagnostic. Check for wrong edges rather than assuming all
   wider spans are equivalent.
2. The installed project-only prompt and catalog suppress reviewer, action,
   event, team, and service relations. Compare abstention cases against the
   fixed prompt and schema. Determine whether result labels require an
   architectural expansion rather than a local transport bug.
3. Hermes rejects multi-segment notes before dispatch. Trace source preparation,
   proposal producer and journal binding, and compare exactly with the 18
   retained failed cases. Test independent of the provider.
4. Stanza itself lacks multilingual or multi-relation capacity versus the
   production recovery route and evaluator intentionally restricting it.
   Compare parser-backed prior evidence, direct Stanza recovery code, and
   fixture language routing.

## Next action

Run discriminating comparisons on saved reports and review independent findings.

## Experiments and findings

- Saved live report `/var/folders/z_/4pzkg4td1gz3vlfjsv6f7xq00000gn/T/memorii-extraction-eval.qnBrcr/class-live.json`
  contains 16 accepted, 30 abstained and four rejected outcomes. Eight
  abstentions match empty gold graphs. The other 22 have expected edges.
- A diagnostic comparison requiring the same predicate and direction while
  allowing a gold endpoint to be contained in the returned span found 16 of
  16 accepted predictions in the corresponding gold graphs. This diagnostic
  does not prove citation correctness or committed graph behavior. Two of 16
  match strict endpoints. The strict exact-citation score is a joint endpoint
  and citation score, rather than a separate citation-only measurement.
- The class fixture uses one English route for all languages. The evaluation
  explicitly skips Spanish before calling Stanza. It therefore cannot prove
  Spanish language routing or actual Spanish Stanza rejection.
- Independent inspection and a five-note controlled instrumented run found
  that the Hermes handoff example produces three segment requests. The
  recovery producer requires exactly one and returns before dispatch. All
  18 previously reported unavailable examples have zero SDK attempts.
  The materializer also currently supplies full source text to each segment,
  a second boundary that must change with multi-segment support.
- The fixed project assertion output schema only allows owner, deadline and
  status. The frozen graph labels contain 15 relation families. This is a
  profile coverage limitation and cannot be repaired by changing the scoring
  logic. The same profile sets every accepted model fact to positive/asserted.
- A controlled installed-wheel negative-ownership probe in offline Docker
  supplied source `Ada does not own Atlas project.` and an otherwise
  schema-valid simulated Luna response asserting an owner. The normal
  installed Hermes writer made one provider call, committed one positive
  `project_owner` claim, and produced a retrieval projection. The saved
  reproducer is `reproduction/negative-owner.py`, SHA-256
  `f20a759150e2bdbea419444be16a7e1cdda7e675bad573111d7bfd4df4a9830e`.
  Two runs reproduced it. Installed linguistic lanes use whole-text
  placeholder tokens with no mentions or clauses and the interpreter marks
  empty assignments stable and hardcodes positive asserted scope. Those
  outputs do not provide the independent validation required before commit.
- On controlled exact hints the date adapter accepts `2027-08-19` but returns
  no normalized date for `22 March 2027`, `next Friday`, or
  `el próximo viernes`. The four observed date responses were rejected, but
  the report does not retain their rejection diagnostics or raw responses.
  Their exact rejection causes are therefore unproven.
- A valid `20270819` source-quoted date normalizes to `2027-08-19`, after
  which the eval scorer cannot locate the normalized value in the source and
  drops the prediction entirely. This can inflate precision by excluding a
  real emitted fact from the denominator. The scorer now records such
  predictions as unscored literals and includes them in precision
  denominators for class and Hermes runs, preserving frozen labels and the
  strict matching criterion. Six evaluator tests passed in offline Docker,
  including compact ISO, repeated literals, ordinary ISO, and both paths. Independent review identified overlapping matches; the follow-up fix searches from the first match plus one and the four focused literal tests pass.

## Fixes identified

1. Before additional production rollout, independently validate Luna
   proposals against source-derived roles, polarity, scope and attribution.
   Withhold when independent evidence is missing, and prove English and Spanish
   positive, negated, quoted, hypothetical and reversed-role cases through the
   installed writer. A single regex or the existing narrow fallback cannot
   supply the requested general multilingual behavior.
2. Support per-segment dispatch budgets and atomic source-wide closure, use the
   correct segment text and spans, and test partial failures, retries and
   replays without bypassing existing writer fences.
3. Expand the governed extraction capability, schemas and validators to cover
   task actions, events, participants, services, teams, temporal expressions
   and other relation families in the user-requested graph. Keep candidate and
   committed state distinct. This is a design and implementation change.
4. Develop multilingual resource routing and validation for Stanza and use
   correctly declared input languages in class-level evaluation. Preserve the
   distinction between parser candidates and independently approved facts.
5. Preserve exact source span and citation metrics while also reporting
   separately named semantic/containment diagnostics and in-profile coverage.
   Never let unscorable predictions disappear from the precision denominator.
   Retain content-free rejection reason codes and distinguish date
   normalization from missing temporal context.

## Next action

Report the diagnosis. A separate implementation operation is required for the
remaining semantic-validation, multi-segment, multilingual, and graph-coverage
gaps. The current plan remains open because those product defects are not fixed.

# Replay and score the world cases

## Scope and acceptance

WER-02/03/04, bound to runtime-only WER-01 bundles. The sole canonical
local entry point is `evals/source_extraction/run_belief_world_evals.py`.
Its producer composes the existing read-only class. Its scoped fixture
reader supplies typed identity and proposition results. Its separate
consumer verifies admitted effects and source receipts. Its scorer
consumes actual replay output only after execution. The decision path
uses the same authorized current input and type of scoped evidence for
reference, learned and omitted-history views. Test exact stage/branch
provenance and demonstrate that changing gold is not a producer input.

| Verification | Required failure signal |
| --- | --- |
| Existing class suite with warnings as errors | Behavioral regression or SDK dispatch mismatch |
| Bundle/admission/decision focused tests | Broken ordering, hidden expectation read, unauthorized scope, lost history, wrong target, stale or rejected input |
| All controlled worlds and both languages | Missing terminal case, known supported branch incorrectly asserted, mutation ignored, or attempt/source accounting mismatch |
| Installed package smoke where available | Import resolves checkout instead of installed class or results diverge |
| Independent focused Level 1 review | Remaining validated implementation or conformance finding |

No live acceptance threshold, migration, releases or external action.
Record control evidence separately from live/fallback runs.

## Execution evidence

- Installed Python sources were checked against the checkout by
  `evals/source_extraction/verify_installed_source.py`. The wheel was built with
  cached setuptools and wheel artifacts, then installed into a temporary target
  directory with Python 3.12.16. This was a feature-local smoke check.
- The existing read-only class and focused evaluator suites passed **144 tests**
  with warnings treated as errors. Ruff, shell syntax, and Git whitespace
  checks passed for the changed surfaces.
- The installed controlled report exercised six realizations, 50 controls,
  52 episode-effect expectations, and 24 decision arms. It found 38 of 38
  trial-eligible opening facts exactly, with 44 supported controls met and
  six historical controls safely contained. Ten episode-effect cases exposed
  richer qualification gaps. All 12 reference/replay dependency comparisons
  changed the structured finding as intended. There were 364 simulated SDK
  dispatches and zero charged attempts.
- The independent review identified false-credit paths for a wrong branch
  effect, a missing dispute, and a fabricated decision trigger. Each was
  remediated and independently retested in both languages. The reviewer
  found no remaining P1 or P2 in the examined delta.
- `evals/source_extraction/run_belief_world_evals.sh fallback /private/tmp/memorii-native-world-evals`
  ran all six realizations with native Stanza in the existing Docker image
  using zero networking and zero live provider attempts. The launcher verified
  the current installed Memorii source. It made 364 physical source evaluations,
  1,092 simulated failure dispatches, produced candidates through the Stanza
  route on 328 evaluations, and returned source-only on 36. It produced
  zero exact opening matches for the 38 eligible facts. For example, it found
  Nerea's name and the literal staff/task codes in each language without
  producing the directed lead relationship or tying the staff code to her
  identity.

| Local evidence | SHA-256 |
| --- | --- |
| `/private/tmp/memorii-world-evals-controlled.json` | `d30347c1f4478c3a899741f19eac51fa2c77ae2ee89ba0e7c18d59a346b876d8` |
| `/private/tmp/memorii-native-world-evals/fallback.json` | `0b6cd0d0852d5f8d3543de5927d18db79ec440e710deeac925001c4058898b0a` |
| Installed controlled wheel | `1095a7975911d6a1c0505f659d66c488a9356ab453e55411aa22cf86913bfec1` |

## Known limits

The deterministic transport intentionally emits a narrow set of grounded
clauses. The test updater applies qualified typed effects and operates in
memory. Preferences, proof authorization, broad permit and access
semantics, and general historical changes remain outside the current trial
qualification capability. The decision evaluator checks structured decisions
and their prerequisites. It does not grade open-ended decision prose.
Both languages are realizations of the same three development businesses.
Provider quality requires a private live run and independent world families
before quality thresholds can be set.

# Add numeric grading to the development jury

- Work type: implementation
- Delivery fidelity: 1, development evaluation
- Parent: [Jury implementation](implementation.plan.md)
- Baseline: the existing eight dimensions, categorical jury contract,
  and committed alias-only training baseline on extraction_evals.
- Status: the expanded joint fixtures and selective citation and badge
  candidate are verified offline. The expanded live training A/B is pending.

## Contract

The saved-world jury scores each selected example from 0 to 5 with Haiku,
Gemini, and DeepSeek. Each dimension has behavior-specific anchors and
bilingual worked examples. The CLI displays a row per dimension and a
column per model. A cell is the mean across that judge's valid scored
examples. Zero is a score. Abstentions, invalid grades, and unavailable
replies remain visible in coverage. Existing exact source ID and quote
checks apply, including for zero.

Numeric training is available by explicit selection. Legacy training
commands and verdict calibration use existing request bytes and labels.
No provider calibration is in scope. No changes are needed to the extractor,
world packet projection, product persistence, or recovery.

## Ownership

`jury.py` owns prompt compilation and vote validation. The CLI owns
mode selection and report output. `jury_score_report.py` owns dimension
averages and rendering. An independent contributor authors the numeric
prompt pack while the coordinator owns code, tests, and acceptance.

## Evidence

- Ruff and 31 focused tests passed. Tests cover out-of-range and
  noninteger grades, the distinction between zero and abstention,
  exact citation rejection, and all eight training rows.
- The default numeric `score` command read a saved `all` world report
  and recorded 144 valid controlled grades for 48 cases. All 24 table
  cells had six grades, three from each language. Numeric training A/B
  emitted separate tables on the same cases.
- All 72 requests in the previous categorical alias comparison stayed
  byte-identical. No provider calls or calibration ran.
- Targeted independent review found no changes required at Level 1.
  remaining_validated_p1_p2: []

## Live training evidence

The [numeric training report](/tmp/world-jury-numeric-training.json)
has SHA-256 `03808e09d970ff96698935e73d1df243e4c8074a6d707f58dfb9c0ada3939d02`.
Recomputed every cell from 48 bilingual cases and reconciled coverage
with the 144 attempted requests. No HTTP 429s, abstentions, or citation
rejections occurred. Every scored reply's evidence was bound.

All six missing grades came from DeepSeek. Each reached the configured
1,536 completion-token cap and had the combined error
`incomplete_or_refused`. The saved error code does not retain the exact
finish reason. Missing grades affected material coverage (1), relationship
semantics (1), temporal commitments (2), and contradiction (2).
Using only the same four scored temporal cases yields 1.75 for Haiku,
2.00 for Gemini, and 1.50 for DeepSeek.

Haiku treated inverse-equivalent Spanish loan wording as a reversal.
Gemini gave full credit on both Clover lease cases, where the candidate
omitted the separate repair-authority relationship. These are judge
disagreements on deliberately mixed training candidates. No calibration
ran.

## Proposed training gate

The current fixture has 16 strong, 16 partial, and 16 failing answers.
On the strong answers Haiku averaged 4.50 (16/16), Gemini 5.00
(16/16), and DeepSeek 4.80 (10/16). Haiku averaged 4.00 on the
Spanish strong answers. Both DeepSeek temporal and both contradiction
strong examples were missing. Raw means on the intentionally mixed
set measure the quality of the fixture candidates.

Use reviewed numeric labels and a detached label file to propose an
agreement score of five minus mean absolute grading error on mixed
development cases. Track valid coverage and keep critical grading
errors visible as separate checks. A raw quality threshold is
meaningful on real extractor outputs or strong reference answers.
Keep new worked examples separate from measured training cases and
hold out whole families for validation and test.

First isolate DeepSeek's completion limit from rubric changes. Then
separately test the candidate-to-source distinction, role normalization
for Spanish relationship paraphrases, and mandatory attribution and
operational prerequisites. Preserve the existing incremental update
rubric as a control. No prompts, thresholds, or data partitions were
changed after this analysis.

## Training labels and DeepSeek cap experiment

Two independent contributors derived proposed numeric reference labels
from the existing 48 candidate responses and their evidence, without
accessing past judge votes or holdouts. The coordinator reconciled the
differences. Finch scores 3 for omitting who took each side, Paperkite
scores 4 because the missing report timestamp leaves the schedule intact,
and Spanish Bluequay scores 4 for imprecise phrasing about signing for
badge receipt. Ember's omitted quarantine is tracked as critical.
The original training data retains SHA-256
`71ffb335793e7bb4bfc2108e64ce8f1ebd9ea259cd0e717bc4c9aec39004f3`.
The separate label file is `jury_training_numeric_labels.json` with
SHA-256 `07254fae4193a01ceafea6c3bcc72782345a20545098327f67c38346c543e75e`.
These are independently reviewed development labels. They are not
human-reviewed calibration evidence.

The gate uses 5 minus mean absolute error on valid grades, checks the
4.5 floor by dimension, model and language, and separately requires
complete grade coverage and no critical failures. The labels are
bound to the full source file digest and attached only after judging.
The [saved report comparison](/tmp/world-jury-numeric-training-agreement.json)
fails the gate with six missing grades and three critical errors.

The 96-seat [controlled cap A/B](/tmp/world-jury-deepseek-cap-controlled.json)
produced all planned replies. All 48 low-cap requests matched the
previous live DeepSeek run. All paired prompt hashes matched, and the
requests differ only at the output cap. The mocked transport test
verified the distinction between a `length` finish and a valid score.
Thirty-three focused tests and Ruff passed. Independent review verified
paired request equivalence, reference isolation, and the agreement
boundary with valid, missing, and serious grading errors.
remaining_validated_p1_p2: []
No paid calls, validation, test, or calibration were run in this iteration.

## DeepSeek cap live result

The [live cap report](/tmp/world-jury-deepseek-cap-ab.json) has SHA-256
`f0b80daae29234f2a48f828514943840939fe2ad8ad91113ecd86b500ef7f1a4`.
All 96 request hashes matched the controlled plan. The 1,536-token arm
returned 25 valid grades, five length stops, and 18 HTTP 429s. The
3,072-token arm returned 28 valid grades, one length stop, and 19 HTTP
429s. There were no refusals, abstentions, or rejected citations.

Four low-cap truncations produced a grade with the larger budget.
The fifth high-cap reply was rate limited. Spanish Honeydew reached
3,072 tokens and truncated. Both arms missed all material-coverage
and identity cases. On the 23 cases scored in both arms, agreement
was 4.78 at the lower cap and 4.83 at the higher cap. Contradiction at
the higher cap had full coverage but scored 4.17. Both arms failed the
training gate. No validation, test, or calibration ran.

## Mistral numeric panel

The default numeric profile now uses Mistral Small 4 in the third seat.
The Mistral pack SHA-256 is
`10fcb8b775c72b598e380e6ad32880386b58dc74413b01c9c64f12542dff0159`.
The eight anchors, examples, training cases, references, strict citations,
and 4.5 agreement gate are unchanged. All 96 Haiku and Gemini requests
match the prior live training run. The DeepSeek cap command still selects
the frozen DeepSeek pack.

Both full controlled runs returned 144 valid replies. Training and
saved-world reports display `dimension | haiku | gemini | mistral`.
Thirty-three focused tests and Ruff passed. No live requests or
calibration ran in this iteration.

## Report scores per test

The display and JSON test table now use eight dimension columns and
name the judges with their individual grades inside each cell. Training
cases occupy separate rows. The eight judgments for a saved world's
language realization share one row. Untested dimensions display a dash.
Abstentions, rejected votes, and HTTP 429s display explicit statuses.
The JSON retains the numeric averages, coverage and agreement.

The offline training and saved-world runs yielded 48 and six rows
respectively. Both retained their 144 prior request hashes and
aggregate results. Thirty-four focused tests passed. The previous
[live training run](/tmp/world-jury-numeric-training-by-test.md)
was also reformatted without sending provider requests.

## Live Mistral panel

The [live report](/tmp/world-jury-numeric-mistral-training.json) has
SHA-256 `e5f3fa2c08bd342d7c303c1e53173f3140388531febb363316f50413a4232b00`.
All 144 request hashes matched the offline plan. The eight-column
[per-test table](/tmp/world-jury-numeric-mistral-training-by-test.md)
shows all 48 cases. This run had 137 valid grades and zero HTTP 429s.
Mistral had four nonliteral citations and two unknown source IDs.
Haiku omitted its citation on Spanish Reedline. No judge abstained.

The training gate failed. Ten of 24 pooled dimension/model groups
and 23 of 48 language-specific groups passed. Six critical errors
were recorded on Ember's missing quarantine and Dustwalk's unsupported
badge merge. All three judges fell below 4.5 on identity resolution,
relationship semantics, and contradiction. No validation, test, or
calibration was run.

## Next action

Run the selective live A/B on the expanded joint EN/ES training fixture
with a cap of 1,728 requests.

## Training-only grounding candidate

`jury_prompts_numeric_grounding.json` has SHA-256
`b23572b79a814b47998b0628cd0bacd57a52b95c85ad45405b59cc3b50a40f60`.
It adds judge instructions and worked examples for exact citation
binding, unsupported same-name merges, and missing dispute attribution.
The Mistral baseline and strict validation are unchanged. Across the
five affected dimensions the 90 baseline requests match the previous
live requests. The candidate differs at 54 seats and the 180-reply
controlled A/B passed transport and evidence checks.

## Joint scenarios

The new training fixture has six scenarios across three bilingual
families and 48 reference labels. Each scenario reuses its complete
candidate and visible history for eight separate dimension judgments.
The controlled all-dimension comparison exercised 288 valid simulated
grades and produced six fully populated report rows per arm.
The CLI checks explicit split and reference digest before dispatch.
The output path guard includes the canonical joint training file in
test mode. The separate held-out fixtures are isolated from prompt
development. A separate author created three held-out bilingual
families with six scenarios and 48 labels, checking only fixture shape
and digest. The training work did not open their contents.

The independent routing review found an output collision with the
canonical training fixture. The guard now rejects that collision.
Thirty-six focused tests and Ruff passed.
remaining_validated_p1_p2: []
No provider, validation, test, or calibration run occurred.

## Combined numeric training default

The first combined numeric training default ran the 48 single-dimension cases and
six joint EN/ES scenarios together. The 54 test rows represent
96 dimension cases and 288 judge seats per arm. The report shows
both fixtures separately and requires both to pass the agreement gate.
Explicit `--training` and `--scenarios` selections remain focused.
At that point the DeepSeek cap comparison still used its original cases.

The controlled combined run's 288 request hashes match the two
previous fixtures' requests exactly. The controlled A/B returned all
576 simulated grades and 37 focused tests passed. No live provider,
validation, held-out test, or calibration run occurred.

## Smaller single-dimension suite

The default numeric training run now selects 16 focused cases from
`jury_training_core.json`, one EN/ES pair per dimension. At this step
the selection manifest still pointed at the original 48-case fixture.

All six joint training scenarios still exercise all eight dimensions.
They now account for 48 of the 64 dimension cases. The default suite
has 22 report rows and plans 192 requests for one arm or 384 for A/B.
The controlled runs returned all planned replies. Retained request
hashes and the full joint section matched the preceding runs. Thirty-seven
focused tests and Ruff passed. No live or held-out datasets ran.

## Retired fixture removed

Deleted the 48-case fixture and removed its 32 unused numeric
references. `jury_training_core.json` now directly contains the 16
active cases, and the matching reference file binds its SHA-256.
The runner accepts one bilingual pair per dimension for training.
Calibration still requires pass, partial, and fail in every dimension
and language. The live report artifacts from the earlier experiments
remain available as evidence.

The offline suite returned 192 valid controlled grades. Every active
request old and new matched, as did the per-fixture tables. No provider,
validation, held-out test, or calibration ran.

## Focused live grounding A/B

The [live A/B report](/tmp/world-jury-numeric-grounding-ab.json) has
SHA-256 `0a1831274001c76bc0023bf7e0f15a66cca02e53740300e37ab12522f0f074de`.
The [per-test comparison](/tmp/world-jury-numeric-grounding-ab-by-test.md)
includes all 30 tests. All 180 live hashes matched the controlled plan.
There were zero HTTP 429s and zero abstentions. Valid grades increased
from 85/90 to 89/90. Mistral's four nonverbatim citation rejections
fell to one on English Broomgate. The baseline also lost Haiku's
English Dustwalk grade for a missing citation.

The gate failed in both arms. Pooled dimension-model checks passed
at 4/15 and 6/15. Critical errors increased from two to three, all
from the unsupported Dustwalk merge. English Gemini corrected 5 to 0.
English Mistral moved from 1 to 5, and English Haiku moved from an
invalid grade to 5. Spanish Haiku retained the incorrect 2.

Contradiction agreement improved for all three judges and remained
below 4.5. All three still scored English Rosehip 5 against a 2
reference, inferring attribution the submission omits. Mistral's
relationship agreement fell from 4.00 to 3.17 because it judged a
correct Spanish lender-borrower paraphrase as a reversal. No joint
live report was present. No validation, test, or calibration ran.

## Selective citation and badge candidate

The new opt-in pack `jury_prompts_numeric_citations_and_badges.json`
has SHA-256
`c4f62fa08d9c34a71cc45d62934de6d3e0a6e1d03271889200a814541fe21f49`.
It copies Gemini's identity requests and Mistral's citation-faithfulness
and incident-decision requests from the focused candidate. These are
the pairs where the English badge verdict or valid citations improved.
All other requests use the frozen Mistral baseline. English Broomgate
still needs live citation evidence.

The all-dimension controlled comparison used the six joint examples
from `jury_joint_training.json`. Every test row had all eight dimension
cells and three judge grades per cell in both arms. All 288 simulated
replies were valid. The 144 baseline hashes matched the previous joint
rehearsal. Exactly 18 candidate requests changed, and those matched
the corresponding requests from the previous candidate.
No provider, validation, test, or calibration run occurred.

## Joint scenario expansion

Added 30 scenario families across distinct business incidents, with 15
families for training and 15 for held-out test. The EN/ES versions share a
split. Each candidate is judged separately across all eight dimensions.
Each joint fixture now has 18 families, 36 localized rows, and 288
digest-bound reference grades. The held-out additions were authored
independently of training and checked for family and source-text overlap.
Each added EN/ES pair uses matching reference grades and critical flags.
The reference grades are author judgments for development.

The default training rehearsal reported 52 rows and 912 simulated grades.
The 192 retained request hashes and 64 retained references matched the
previous run. The joint-only rehearsal reported 36 rows and 864 simulated
grades per arm with exactly 108 request differences on the expected
dimension and model pairs. The prompt packs and strict citation checks
were unchanged. Forty-two focused tests and Ruff passed. No live provider,
validation, held-out test, or calibration run occurred.

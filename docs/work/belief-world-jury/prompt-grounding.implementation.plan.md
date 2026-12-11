# Tune the world jury against live training failures

- Work type: implementation
- Delivery fidelity: 1, local development evaluation
- Parent: [Jury implementation](implementation.plan.md)
- Status: alias-only pack adopted as the standing training baseline.

The first OpenRouter [training report](/tmp/world-jury-training.json) gave
93 of 144 exact verdicts for the original general prompt and 91 of 144
for the original tailored prompt. The general arm was the first baseline.
Both arms gave a pass consensus on 12 of 16 provisional partial cases.
Both repeatedly accepted the unsupported same-name merge, and the
tailored arm rejected a faithful Spanish inverse formulation. The
revised rubrics now require a comparison with the actual
candidate. It tests omissions, candidate citation coverage, independent
corroboration, and a named next step separately.

The explicit candidate configuration is
`jury_prompts_candidate_grounding.json`. The new training cases are
`jury_training_candidate_grounding.json`. Both use the eight runnable
dimensions. The approved [ten-dimension design](../../design/belief_world_jury_dimensions.md)
is a separate evaluator change. The experiment keeps the existing prompt
pack, training data, calibration data and deterministic grader available
as prior evidence. The runner requires one model order across the arms
and preserves both prompt pack SHA-256 digests.

## Evidence

- 22 installed-package jury tests passed with warnings as errors.
  Ruff and Git whitespace checks passed.
- The controlled run exercised 48 complete panels per arm and 288 simulated
  votes. It completed without model requests.
- All 48 general prompt hashes agreed with the uploaded live report.
  All 144 matched calls had identical user messages and models for the
  two arms. The candidate added 20 training examples. The 48 fresh
  training cases are disjoint from the first training set and the held-out
  calibration set.
- Local candidate digest over the prompt/case files, runner, tests and
  README is `2962a255d99c822033bbdc0af1b812d50f54daf262447f94dfe2aaea9af8b0ba`.
  The controlled report is `/private/tmp/world-jury-grounding-controlled.json`.

## Live A/B evidence

The [follow-up training report](/tmp/world-jury-grounding-ab.json) is
`18f5987fe0699f3f4fdce9e892a94bc3f179efd6a5871926cfede2f23303ee8d`.
It used the frozen general pack, the candidate pack, and the fresh
48-case training set. All 25 unavailable votes are tailored Haiku
HTTP 429 responses. The general arm submitted 141 valid votes and
three unbound evidence votes. The tailored arm submitted 119 valid
votes. Complete panels were 45 of 48 and 23 of 48, respectively.

On the 118 judgments returned and valid in both arms, exact agreement
rose from 75 to 98. English improved from 38 to 50 of 60 and Spanish
from 37 to 48 of 58. Expected partial cases improved from 9 to 32 of
40 paired votes. Expected pass and fail totals were unchanged on
their corresponding paired subsets. The English badge merge regressed,
the Spanish merge remained correct, and the Spanish inverse loan example
received three passes instead of two. The Spanish materials case lost
consensus by over-penalizing an omitted company name. These are
provisional training labels, with no held-out measurement.

## Follow-up candidate

The user asked to tune from the returned votes. The focused rerun keeps the
previous tailored pack as its baseline and selects 30 existing bilingual
training cases for five revised dimensions. The other three dimension
rubrics and examples are byte-equivalent at the data level. The earlier
25 HTTP 429 replies remain unavailable in their original report.

- Material coverage requires a failure when the only accurate detail is
  incidental. It preserves credit for an equivalent direction concerning
  a uniquely identifiable work object.
- Identity requires an explicit join beyond repeated display names and
  keeps a missed documented alias distinct from an unsupported merge.
- Relationship semantics asks for normalized semantic roles in both
  clauses and grades a missing material authority separately.
- Conflict handling requires each material speaker-to-claim mapping to
  appear in the candidate before awarding full credit.
- Incremental updates put an unauthorized material mutation ahead of
  otherwise correct operations when selecting a verdict.

The new pack `jury_prompts_decision_boundaries.json` adds 16 English and
Spanish contrast examples. Its SHA-256 is
`195806c36ff4f2407d6025b1e3e4c7ad3f6c8625b47acb879f51841ed9fead9b`.
The paired launcher alternates which arm runs first for each model and
case. Twenty-three pytest checks and Ruff passed. The controlled run
produced 90 valid votes per arm and used zero OpenRouter requests. Every
baseline request hash matched its original counterpart, including hashes
recorded for earlier rate-limited replies. The tests also confirmed a
late rate limit could affect both arms while retaining earlier votes.
The temporary eval directory no longer has Git metadata. Verification
used file and request digests directly.

## Focused live result

The [focused report](/tmp/world-jury-boundaries-ab.json), SHA-256
`3729e717f6a108e5d0153c1c462564bc26ff80bde516f4b5cd54d8efdda22dd5`,
made all 180 requests without a 429. Its 90 baseline requests match
the previous tailored run exactly. Among 87 paired valid votes, exact
agreement improved from 62 to 81. English improved from 31 to 42 of
45, and Spanish from 31 to 39 of 42. Matching panel outcomes went from
21 to 26 of the 30 eligible cases. One baseline and three candidate
votes failed evidence binding.

The English unsupported badge merge changed from an incorrect pass to
a correct fail consensus. The Spanish pair retained two correct votes
and lost consensus when the third vote failed citation binding. The
English known-alias omission regressed from partial to pass. In
Spanish, the inverse loan gained a unanimous pass and the lease example
reached a correct partial consensus. Haiku still described the correct
lease paraphrase as a reversal. The unauthorized deletion got six
correct fail votes across the two languages, up from two. No calibration
was run.

## Identity and citation follow-up

Use `jury_prompts_decision_boundaries.json` as the frozen baseline.
The candidate `jury_prompts_identity_and_citations.json` has SHA-256
`c901ef85eea653090b2c4231be8fed1212cb106ba3cdb5e281d227795e107f80`.
It adds ten bilingual training examples clarifying an unsupported
same-name merge, an explicitly verified badge change, an omitted
documented alias, and a Spanish lease paraphrase versus a real role
reversal. Compare the parties in the same roles before deciding the
relationship verdict. The four selected rubrics show how to bind a
short, literal evidence clause to its exact source ID.

Vote validation retains the prior error category and reports detailed
failure reasons without saving the rejected quote. Accepting a vote
still requires the same source and substring checks. The offline
training A/B exercised 24 cases with 72 valid controlled votes per
arm and zero OpenRouter requests. All 72 baseline hashes matched
the previous live report, with 36 from each language. Twenty-three
focused tests and Ruff passed. No calibration run was requested or
executed.

## Identity and citation live result

The [live report](/tmp/world-jury-identity-citations-ab.json) has SHA-256
`c57d34b5de06ec0b63ad729e4d35edd4b20937f6ea0d1a140d1c079767be026d`.
It used all 72 frozen baseline request hashes and had no HTTP 429s
across 144 requests. Both arms matched 68 of 72 planned votes and
22 of 24 case labels at consensus. English matched 35 of 36 votes
in each arm. Spanish matched 33 of 36 in each. On the 69 valid paired
votes, the baseline matched 66 and the candidate matched 67.

Both arms unanimously rejected both unsupported badge merges. The
English alias omission gained one correct partial vote from Gemini.
Mistral regressed from partial to fail on the Spanish alias omission.
Both arms judged the Spanish lease partial unanimously. The candidate
corrected Haiku's mistaken reversal explanation while preserving its
verdict.

The baseline had one missing citation on Spanish Reedbank. The
candidate fixed that reply and registered two new evidence failures:
the English Osprey Haiku vote lacked citations and the Spanish Fern
Gemini quote was nonliteral. All three previously targeted invalid
votes passed validation in both live arms. This does not support an
overall citation reliability improvement. No calibration was run.

## Targeted worked votes

The frozen decision-boundaries pack remains the baseline. The candidate
`jury_prompts_citation_and_alias_examples.json` is
`edae0199ac183f266994a29a567c1068c15985863d95a0a4aed1e3c3ea6bee83`.
It uses seven bilingual training examples with complete, validated
vote JSON. Only the three observed model and dimension pairs change.
Haiku practices a substantive verdict with a literal citation for an
unsupported inference. Gemini practices copying an accented clause
from the exact incoming source for an attachment. Mistral sees the
difference between omitting a known alias and asserting a false
separation in both languages. The exact vote and citation validation
code is unchanged.

The focused training A/B covers 18 existing cases and 108 requests.
All 54 baseline requests matched the last live report. The candidate
changes 18 of its 54 requests, with the other 36 byte-identical as
comparisons. The seven worked votes passed the strict source and
substring validation. Twenty-three focused tests passed and all
108 simulated replies were valid. No calibration ran.

## Worked votes live result

The [live report](/tmp/world-jury-citation-alias-ab.json) has SHA-256
`303b00497c801ce0364eefd3872a2a8afc9eefd88ae3527bfe75f569d01142ed`.
All 54 baseline requests matched the previous baseline requests.
There were no HTTP 429s across 108 dispatches. Both arms matched
25 of 27 planned English votes and 24 of 27 Spanish votes. Both
matched 15 of 18 panel labels and 48 of 52 paired valid votes.

The earlier English Osprey missing citation and Spanish Fern
nonliteral citation both passed in both arms. Neither arm had a
nonliteral citation. Each arm had one missing citation from Haiku
in Spanish. The baseline failure was Horizon receipts and the
candidate failure was Osprey hoist. Mistral gave the correct
partial on both alias cases with the candidate. The Spanish result
ties the same-run baseline and corrects Mistral's earlier fail.
The English result improves on Mistral's baseline pass, while
the full English panel still erred. No calibration ran.

## Haiku evidence and English aliases

The candidate `jury_prompts_haiku_evidence_and_alias.json` has SHA-256
`806fcc348d22971bd290de7580a098792e2705452b909ef3c4842b0c80c3489a`.
The decision-boundaries pack remains the frozen baseline. The candidate
copies Mistral's identity instructions from the last worked-votes pack.
English examples for Haiku and Gemini contrast two accurate observations
with an omitted actor link against an explicit, grounded alias link.
Haiku's contradiction examples show how to cite the actual limit on a
claim or the attributed report that the submitted answer omits.

The candidate requests a nonempty citation array for substantive Haiku
votes in identity and contradiction. Abstention accepts an empty array.
The returned vote still goes through the same exact source-ID and
substring checks. Ten worked votes passed the request schema and local
evidence validation. The controlled EN/ES run used twelve training
cases, passed all 72 simulated votes, and sent zero OpenRouter calls.
All 36 baseline request hashes matched the last live training report.
Twenty-four focused tests and Ruff passed. No calibration ran.

## Haiku evidence and English aliases live result

The [live training report](/tmp/world-jury-haiku-evidence-alias-ab.json)
has SHA-256
`c3452cfde74aca094119a49a5d91ea2d110bec70ef0601edc8789b8dfe285176`.
The 72 request hashes matched the offline request set. Both arms recorded
zero HTTP 429s. Exact verdicts rose from 17/18 to 18/18 in English and
fell from 16/18 to 13/18 in Spanish. Exact consensus held at 6/6 in
English and fell from 5/6 to 4/6 in Spanish.

Haiku had zero missing or nonliteral citation rejections in both arms.
It cited all six English cases in both arms. In Spanish, valid cited
votes fell from six to three. The candidate emitted uncited abstentions
on Atlas, Pebble, and Osprey despite reasons that supported pass,
partial, and fail respectively. The baseline gave the expected cited
verdicts on all three. These results do not support adopting the schema.

Gemini switched the English Pebble alias omission from pass to partial,
joining Haiku and Mistral for a unanimous candidate verdict. The
same-run baseline already had a correct majority. Mistral retained the
Spanish Pebble partial from the previous candidate and corrected the
same-run baseline pass. Its Spanish Atlas verdict moved from the
expected pass to partial. One Mistral citation in each arm referenced an
unknown source. The baseline rejection was Spanish Reedbank and the
candidate rejection was Spanish Maple. No calibration ran.

## Spanish citation examples with the original vote format

The candidate `jury_prompts_spanish_citations_and_alias.json` has
SHA-256 `f9436b6181272b1059bb4af36f819858d665f2841af7ad9860b5618c359072d1`.
The response format is again the flat baseline schema for every seat.
The Spanish Haiku instructions include five new worked votes for
documented or missing alias links, unsupported identity merges,
unsupported inferences, and missing source attribution. The source ID
and exact quote checks are unchanged.

All 36 baseline requests matched the previous live report. The 12 Gemini
and Mistral identity requests match the preceding candidate byte for
byte. Haiku's English requests match the frozen baseline. The six Spanish
Haiku requests in the selected dimensions use the new examples. All five
worked votes passed the exact evidence checks. The focused suite passed
24 tests, Ruff passed, and the 72-vote simulation sent zero OpenRouter
calls. No calibration ran.

## Spanish citation examples live result

The [live training report](/tmp/world-jury-spanish-citations-alias-ab.json)
has SHA-256
`52765fac9f76858e1a66e9d0094ecd24141cf1bd3b225bd7d5e144236f5e84da`.
All 72 live request hashes matched the controlled run. Exact verdicts
rose from 15/18 to 17/18 in English and fell from 15/18 to 14/18 in
Spanish. Exact panel consensus stayed at 5/6 in English and 4/6 in
Spanish. No request reported HTTP 429.

With the flat schema, both arms recorded zero Haiku abstentions, down
from three in the previous candidate's Spanish votes. Against the
same-run baseline, valid cited Spanish Haiku votes fell from five to
four. The candidate fixed the missing Pebble citation and lost citations
on Maple and Reedbank. No nonliteral quotes were rejected. Haiku also
missed a citation on English Pebble with its baseline-identical request.

Gemini and Mistral both gave the expected partial on English Pebble,
up from pass in the baseline. The panel could not form consensus
without Haiku's valid vote. Spanish Pebble gained unanimous partial
and Mistral kept its correct pass on the resolved Spanish Atlas case.
Mistral's unknown-source rejections in Spanish rose from one to two.
No calibration ran.

## Spanish identity examples with baseline contradiction prompts

The candidate `jury_prompts_spanish_identity_and_alias.json` has SHA-256
`4693779fb26d8ca2da19aa29f304dfa8c7b9ffbb603d2b1f716ff6e7b5af29b4`.
The alias instructions and Haiku's Spanish identity examples carry over
from the previous candidate. Contradiction uses the frozen configuration.
No citation validation or runner changes were needed.

All 18 identity candidate requests matched the previous live candidate.
All 18 contradiction candidate requests matched the baseline. All 36
baseline requests matched the previous live baseline. The focused suite
passed 24 tests and the offline training A/B passed 72 simulated votes.
No OpenRouter requests or calibration ran.

The temporary extraction checkout later failed to import the Luna
transport. Its package was missing 2,117 committed files. Restored the
absent package files from the extraction branch revision `5397b2f4`
with exclusive writes. The recovered offline A/B matched the previous
controlled results exactly across both arms, and 24 focused tests passed.

## Spanish identity examples live result

The [live training report](/tmp/world-jury-spanish-identity-alias-ab.json)
has SHA-256
`94136292d8c33666dcfe613672c5c4e65277dbfabe969c9c2c5fbdf2a690d3ab`.
All 72 live request hashes matched the controlled plan and no request
reported HTTP 429. Correct identity votes rose from 6/9 to 9/9 in
English and fell from 9/9 to 8/9 in Spanish. Across both dimensions,
correct votes rose from 14/18 to 18/18 in English and fell from 17/18
to 15/18 in Spanish. Correct panels moved from 4/6 to 6/6 in English
and from 5/6 to 3/6 in Spanish.

Haiku's cited Spanish identity votes fell from 3/3 to 2/3 because the
candidate omitted its Pebble citation. Neither arm recorded any
abstentions or nonliteral quotes. This reverses the Pebble citation
outcome of the preceding live round on the same identity requests.
English Pebble improved from unanimous pass to unanimous partial.
Mistral correctly voted partial on Spanish Pebble in both arms and
kept the correct pass for the resolved Spanish Atlas alias. Spanish
Pebble could not form candidate consensus without Haiku's vote.

In the byte-identical contradiction controls, Haiku missed the baseline
citation on English Osprey and the candidate citation on Spanish Maple.
Mistral used an unknown Spanish Reedbank source ID in both arms.
These changes in the controls demonstrate run-to-run variability.
No calibration ran.

## Gemini and Mistral alias instructions only

The candidate `jury_prompts_alias_only.json` has SHA-256
`9aa7c0511ecde7bb5960f728cfe1fad1dfed53b2e66dc9f782bab42d63b348ff`.
Only the Gemini and Mistral identity prompts differ from the standing
pack. All 12 changed request hashes match the last live candidate.
Every Haiku request and every contradiction request matches the baseline.
The scorer still requires exact source IDs and verbatim quotes.
The 36 standing requests match the last live baseline. The controlled
A/B returned 72 valid simulated votes and the 24 focused tests passed.
No paid requests or calibration ran.

## Alias-only live result

The [live training report](/tmp/world-jury-alias-only-ab.json) has
SHA-256 `5f3cca35e340b7e8f76160dca270a99701757751e4a062b2d256c6d5170cce8b`.
All 72 request hashes matched the controlled plan. No HTTP 429s or
abstentions were recorded. Both English and Spanish identity scores
improved from 7/9 to 8/9 correct votes and 2/3 to 3/3 correct panels.
Across both dimensions, correct panels rose from 5/6 to 6/6 in English
and from 2/6 to 4/6 in Spanish.

English Pebble changed from pass to partial after Gemini switched to the
correct partial and Mistral retained it. Haiku still voted pass. Spanish
Pebble went from pass to unanimous partial after Gemini and Mistral both
changed votes. Mistral downgraded the explicit Spanish Atlas alias to
partial, while the Atlas panel retained the expected pass.

Haiku cited all three Spanish identity votes in each arm. Across both
dimensions, Haiku cited 5/6 Spanish votes in the baseline and 6/6 in the
candidate. The difference was a baseline missing citation on Spanish
Osprey despite identical Haiku requests. Mistral's unknown-source
rejections on Spanish Maple and Reedbank appeared in both arms. Gemini
had a nonliteral quote on Spanish Maple in the candidate. Contradiction
requests were identical across arms. No calibration ran.

The standing training command uses `jury_prompts_alias_only.json` as
`--baseline-prompts` with
`train --variant both --baseline-style tailored` for future EN/ES
prompt comparisons. Keep `jury_prompts_decision_boundaries.json`
as the historical comparison. This development baseline is based on
the live training comparison.

## Remaining identity errors

The alias-only arm correctly judged all six EN/ES identity cases at
panel level and 16 of 18 individual votes. Two individual errors
repeat on matched request hashes in saved training reports:

- English Pebble. Haiku used the source's documented alias to give the
  submission credit for a link its own text omits. The same request
  had six correct partials, four incorrect passes, and one rejected
  missing citation in the saved reports.
- Spanish Atlas. Mistral graded the supported alias as an omission even
  though the submitted apposition explicitly joins the full name,
  employee code, and alias. The same request had three passes and
  two partials. Mistral's improved Spanish Pebble vote was correct in
  all five matched replies, and it rejected the unsupported Horizon
  merge in all five matched replies per language.

The matching replies describe observed repeatability on these cases.
They do not establish accuracy on new cases. Preserve the committed
baseline and strict citation checks. No new model calls or calibration
were used in this review.

## Haiku EN and Mistral ES identity A/Bs

Both variants use the alias-only baseline and the strict citation
validator. `jury_prompts_identity_haiku_en.json` asks Haiku to find
the identity link in the English submission. The Spanish Mistral
variant, `jury_prompts_identity_mistral_es.json`, shows that a compact
name, ID, and alias phrase can establish the identity.

`jury_training_identity_contrasts.json` provides fresh bilingual cases
with an explicit link, an omitted link, an unsupported merge, and
correctly preserved ambiguity. None of their evidence appears in the
new worked examples. Each test exercises the targeted language twice
with 24 seats per repeat. All four worked votes passed strict citation
checks. The four offline runs recorded 96 valid simulated votes and
changed just the four intended judge requests per repeat. Requests
matched byte for byte between repeats. All 24 focused tests passed.
No calibration ran.

## Repeat A/B live results

The [four live reports](/tmp/world-jury-identity-ab.vERj6X) matched
the offline request hashes. They recorded 96 OpenRouter attempts,
zero 429s, and four rejected votes for missing citations. All four
were Haiku. Every accepted citation rechecked against its exact
source. No calibration ran.

In English, Haiku scored 7/8 correct and 7/8 valid cited votes in each
arm, with zero abstentions. It judged the omitted alias partial in
both repeats in both arms. The first-repeat missing citation moved
from the explicit alias in the baseline to the preserved-ambiguity
case in the candidate. English panels tied at 7/8. On unchanged
requests Mistral misread the explicit English alias in three of four
replies.

In Spanish, Mistral scored 6/8 correct in each arm. The explicit
alias improved from 0/2 to 2/2. In repeat two the candidate softened
the unsupported merge from fail to partial and abstained on the
correctly preserved ambiguity. The abstention included valid
citations. Spanish panels improved from 6/8 to 8/8 alongside two
missing Haiku citations in the baseline on unchanged requests.
The target judge did not improve overall in either language.

## Next action

Keep the alias-only pack as the training baseline. Review any further
Mistral prompt variant against all three identity boundaries before
considering promotion.

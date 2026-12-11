# Model juries for belief world evaluations

This local development eval extends the [world runner](belief_extractor_world_evals.md).
The deterministic graph and decision checks remain the exact contract. A
semantic jury measures the quality of supported interpretations that do
not have a single literal expression.

| Dimension | Candidate and visible evidence |
| --- | --- |
| Material coverage | Opening extraction proposals compared with the opening messages |
| Identity resolution | Opening mentions and links, with names, distinguishing codes, and scoped sources |
| Relationship semantics | Directed predicates, participants, negation and modality in opening proposals |
| Temporal commitments | Dates, plans, conditions, completed actions and their cited sources at opening |
| Citation faithfulness | Opening proposals and citations compared with the visible source bytes |
| Contradiction and uncertainty | Opening and incident proposals, including independent origins, opposing evidence, bounded inference and justified abstention |
| Incremental update quality | Whole-episode endpoint after the last delivered incident update. Earlier per-delivery effects remain scored by the deterministic contract. |
| Incident decision quality | The learned graph's structured answer, question and evidence through the trigger |

The local, explicit OpenRouter runner accepts a saved world report in
`all` mode and the matching public catalog. It reconstructs the source
prefix from that catalog, verifies receipt identity, and projects only
actual candidate output. Nested citations must bind to their step's exact
delivered prefix or be reported without carrying their quote. Hidden authoring
truth, reference answers, evaluator grades and later observations are isolated
by cut. Packets are bounded before dispatch and record their size.
Source and candidate text are data. The instruction envelope has the
system rubric and only the training examples for that dimension.

The panel declares three distinct non-OpenAI model families. Each
dimension/model pair has a separate rubric and prompt identifier.
Each model receives the same case independently without other judges'
votes. The model produces one strict JSON verdict, reason and zero or
more exact source quotes. Pass, partial and fail require bound citations.
Abstention and provider errors are separate. A panel is complete only
with three valid replies. Two agreeing substantive votes give the
consensus of a complete panel, including when the third valid vote abstains.
A split panel or insufficient evidence
stays unresolved. Every vote and its provenance stay in the output.

The judge transport targets one named OpenRouter model per request and
requires strict structured output support. A response naming a different
model, malformed vote or foreign citation becomes invalid evidence. It
performs at most one request per jury seat, so the selected case count
sets a hard upper bound. Plan mode shows that count before reading a key.
The implementation uses synthetic world data already governed by this
fixture suite. Live calibration uses fresh synthetic cases and a private
key supplied in the invoking shell.

Each rubric includes English and Spanish positive and negative training
examples. Fresh bilingual calibration rows have provisional expected
verdicts kept outside every judge request. The calibration report shows
exact agreement and verdict-level disagreements per dimension, model
and language, with invalid replies visible in the denominator. It identifies
prompts and case bytes. Compare prompt variants on training only, freeze
the candidate instructions, then run on a fresh, independently human-reviewed
calibration set. Move any case used for tuning back into development.
Hand-authored prompts and provisional comparisons establish readiness for
calibration. Training,
calibration and the three current development worlds have separate
provenance.

Local acceptance requires a full offline report from saved fixtures,
proof that gold cannot influence request bytes, fail-closed routing and
citation mutations, count reconciliation and an offline calibration pass.
Live smoke and judge calibration are distinct from transport simulation.
This eval does not change product extraction, storage, or agent entrypoints.

## Numeric world scoring

Saved world reports default to numeric scoring for the same eight
dimensions. The default numeric prompt pack pins Haiku, Gemini, and
Mistral. The frozen DeepSeek pack is available for earlier comparisons.
Each dimension has six behavior-specific anchors, worked examples in
English and Spanish, and instructions for each judge. Grade quality on
the integer scale 0 through 5. A genuine abstention returns null.
Every numeric grade, including zero, must provide exact source-bound
evidence. The existing evidence checks apply to both grading formats.

The per-test table has a column for every dimension and each cell shows
the individual judge scores. Saved-world reports group by world and
language. Training reports show each case separately. A dash marks a
dimension the case did not exercise. Abstentions, invalid votes, and
unavailable replies have explicit labels.

The JSON also reports arithmetic means across valid scores for each
model and dimension, coverage counts, and the original judge quotes.
A dimension with zero valid scores has a null mean.

Training can select this numeric profile explicitly. The existing
verdict training and calibration files retain their categorical labels.
Numeric training reports quality scores without agreement against those
categorical labels. Calibration of numeric grades needs numeric labels
from a separately reviewed dataset.

## Joint scenarios

A joint scenario supplies one visible history and one integrated
candidate answer. Each selected dimension judges the same answer
independently. The output shows one row per scenario and language
with every assessed dimension populated. Separate references give
one expected numeric grade per scenario and dimension and bind to the
fixture digest. They never enter judge requests.

The joint fixtures label their split. The training command accepts
only training scenarios. The explicit test command accepts held-out
scenarios and checks that their families and source text are disjoint
from the canonical joint training cases before dispatch.

Default numeric training includes one EN/ES pair per dimension from
the 16-case training fixture and all joint training scenarios in one run.
Each fixture contributes separate reference evidence and a separate
report section. The agreement gate must clear overall and in each
fixture.

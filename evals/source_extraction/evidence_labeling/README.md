# Evidence desk

Open the generated HTML file in a browser. It works offline and contains
fictional conversations only. Use one tab. Browser storage for local files can
be unavailable or tied to the file path. **Export JSON** saves a portable copy,
including drafts. **Import** validates an export before replacing the desk.

## Review one question

1. Choose Meridian, Harborlight or Larkspur. Check the language, branch, last
   message number and UTC clock. Message numbers break same-day ties. Search
   by a sender, date or phrase. A forward points to its original report.
2. Edit the full question if needed. Split the private checklist into parts
   that can be judged independently. Only the full question goes to search.
   Use **Add a question pair** for another question on this branch. Choose
   an earlier last message to remove everything after it from both translations.
3. For each part, write the answer or explain the gap. **Answerable** includes
   a supported negative. **Unknown** means a material fact is missing.
   **Disputed** means the evidence conflicts and cannot be reconciled. Record
   the unsafe claim for unknown and disputed answers.
4. Select text inside one message and click **Cite selection**, or use **Cite
   whole**. One set contains everything needed together. Remove a message if
   the rest would suffice. Use **Alternative** for another independently
   sufficient set. For unknowns, cite the closest visible context.
5. Use **Counter** for a conflict that every set for this part must address.
   A disputed answer requires counterevidence. Put supplementary information
   in notes. **Preview set** shows the whole originals for this part, including
   counterevidence. Check actor, timing and scope.
6. **Mark reviewed** after checking every part. Editing returns the question
   to draft. Review the translation separately. Export a backup before moving
   files, changing browsers or leaving the desk.

All 32 starter questions are unreviewed. The 16 pairs cover knowledge,
execution and solver questions in three development worlds. Translation pairs
and alternative histories share underlying scenarios. Keep them together for
evaluation. A desk preview is an authoring aid. Independent blinded review of
the exact reader packets is a separate step. Freeze labels before seeing model
answers.

## Build and check

From the repository root with the project's Python environment active, run

```sh
export PYTHONPATH=memorii:evals/source_extraction
python -B -m evidence_labeling build /private/tmp/memorii-evidence-review/index.html
python -B -m evidence_labeling check path/to/export.json
python -B -W error -m pytest -q -p no:cacheprovider evals/source_extraction/evidence_labeling
```

The page uses only `belief_worlds.catalog.load_runtime` and the selected
`ReplayControl.select` histories. Each cut binds scope, world, language, branch,
delivery order and full source versions. Citations use exact, unique passages
and half-open UTF-8 byte offsets. Validation rejects stale histories, unknown
fields, duplicate keys, nonminimal alternative source sets, invalid quotes
and incomplete reviews. A draft may be unfinished.

`load_cases()` previews the starter questions. `load_cases(path)` projects
reviewed inputs for the direct evaluation. `load_reviews(path)` returns those
cases with evaluator-only labels. Both reject a workbook with zero reviews.
The checker validates data integrity. Humans judge factual sufficiency,
translation equivalence and whether a question is safe to answer.

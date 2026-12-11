# Audit uncertain-event labels and compare schedule citation protection

- Work ID: schedule-confirmation-ab
- Work type: implementation
- Delivery fidelity: Level 1, offline direct evaluation
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Uncertain-event examples](uncertain-event-prompt-ab.implementation.plan.md)
- Related WorkPlans: [Standing temporal validation](standing-temporal-validation.implementation.plan.md)
- Canonical inputs: committed `5397b2f4`, saved live Luna comparison and standing regression reports, strict scorer
- Expected outputs: preserved v1, audited v2 labels, and paired offline evidence for an optional Stanza schedule citation guard

## Scope and acceptance

Audit all 20 absolute-calendar labels against the existing convention. Save
a separate version only for a confirmed label-type error, preserving source
text, spans, other entities, states, relationships, evidence and ordering.
Score both saved prompt arms against both label versions. The rebound graphs
must be identical across the label versions.

Compare standing-temporal-v2 with an opt-in schedule citation guard on the
same proposals and Stanza assets. A separately scoped writer builds and tests
the guard from training evidence. Graph invariants cover entity spans, states,
directed relationships, unrelated quotes and rejections. Record any changes
in exact citations and complete graphs in both languages. Replay an additional
saved standing EN/ES set to check for losses. The runner must add zero provider
calls and preserve the strict scorer. The sealed test set and Hermes are outside
the operation.

## Audit

V1 SHA-256 is `50d50668dd60a8ba06f7572a73a9101d86fcb96b221c65ce839b1ced05f7eaea`.
The absolute-date labels in the earlier standing v1 and v2, English assignment,
and planned-assignment validation corpora all use `time_expression` (46 total).
The frozen Luna prompt contract and the uncertain-event training additions
also use `time_expression`. V1 uses `date` ten times per language. An
independent audit verified the twenty byte-level replacements, all exact
source spans, 20 unchanged relationship links, and 10 unchanged planned states.
V2 SHA-256 is `16a59b05fa2172b0860dd56d9c2dd02633298377c3d8c8941e741307703de097`.
Ambiguous extra facts, event types, and citations remain outside this
mechanical audit.

Installed offline replay reproduced both saved v1 prompt arms and verified
identical candidate digests case by case under v2. The standing English arm
went from 13 to 23 matched entities out of 25 and from zero to one complete
graph out of eight (seed bank). Standing Spanish went from 11 to 20 matched
entities and stayed at zero complete graphs. The experimental prompt matched
22 English and 21 Spanish entities after the correction and stayed at zero
complete graphs in both languages. Exact relationship, state, and citation
counts were identical before and after the label-only correction.

## Citation guard A/B

The opt-in replay keeps the original schedule assertion when Stanza links
a confirmation marker in the discarded prefix to the same planned action
and the marker is corroborated by a bound assignment or planned state.
Existing date rebinding runs independently of the citation decision. Positive
and negative proof cases use independent bilingual training examples. All
four positive confirmation examples passed with installed Stanza English
and Spanish packs, including direct and nominal confirmation patterns.

The installed offline replay passed 97 focused tests and then scored 48
paired proposals from three saved EN/ES arms against the same strict scorer.
The control reproduced both frozen saved Stanza reports. The runner records
the source-arm, saved-control, label, and comparison hashes and checks per-case
graph changes. Independent review found a missing saved-control hash in the
output, which was added before the final run.

| Saved arm | Exact citations EN / ES control to guard | Complete graphs EN / ES control to guard |
| --- | --- | --- |
| Uncertain-event standing prompt, corrected labels | 4 / 5 to 6 / 5 | 1 / 0 to 1 / 0 |
| Uncertain-event example prompt, corrected labels | 6 / 4 to 6 / 4 | 0 / 0 to 0 / 0 |
| Standing temporal regression | 11 / 9 to 11 / 9 | 5 / 3 to 5 / 3 |

The two restored English `scheduled_for` citations come from hydrography
and lighthouse. Hydrography still proposes an extra document and target
link relative to the labels. Lighthouse still has an extra ladder mention
and an overlong assignment citation. All 48 guarded comparisons preserved
entities, event states, directed relationships, non-schedule bound quotes,
existing exact citations, and binding rejections. The candidate remains
opt-in. There were zero provider calls.

Report: `/private/tmp/memorii-schedule-confirmation-ab.JMosIF/schedule-confirmation-ab.json`.
SHA-256: `fa80b01d1ebd7f7db26d4827580e71e0ad5fa46d47bc4c1935a858f403fd8d05`.

## Follow-up

Measure the candidate on a fresh bilingual validation set before deciding
whether to promote it to the standing replay profile.

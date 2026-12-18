# Direct open question retrieval

- Work ID: message-search
- Work type: investigation
- Delivery fidelity: Level 1, reversible direct prototype on one saved corpus
- Status: complete
- Coordinator: primary thread
- Created: 2026-12-16
- Last updated: 2026-12-16
- Parent WorkPlan: None
- Related WorkPlans: memory-decision-runner.plan.md, memory-contribution.plan.md
- Canonical inputs: decision_pilot.cases, pinned occurrence-population-live.lhxeltxw, open questions
- Expected outputs: evals/source_extraction/message_search, launcher and local comparison

## Objective
Estimate what annotation search, iterative expansion and set reranking add to full-text retrieval. Distinguish missing evidence from poor use of visible evidence.
## Completion Contract
Exercise all 27 records in isolated histories. Freeze open prompts and evidence requirements before looking at results. Compare equal top-k budgets, paired gains and losses, first-stage coverage, and raw-only answers separately. Provide a reproducible local report with negative controls and limitations.
## Scope
Offline research. No package, database migration, production, other worlds, paid calls or agent integration. No new extraction. Release and transfer evidence deferred.
## Constraints And Invariants
Cumulative arms. No benchmark labels, multiple choice answers or future message in index or search. Hide annotations and arm names from the reader. Grounding, answer accuracy and retrieval are different observations.
## Sources Of Truth
AGENTS.md, .agents/PLANS.md, docs/IMPLEMENTATION_RULES.md, docs/design/{memorii_spec,semantic_temporal_retrieval,latent_graph_simulator,prompt_contracts,memory_decision_experiments}.md. Prior pilot code and tests in evals/source_extraction.
## Current State
Base codex/extraction-recovery bc2816c1. Isolated staging /private/tmp/memorii-search.CW0dgjtL. Preserve all pre-existing files. The shared checkout has unrelated changes.
## Assumptions And Open Questions
Use the Mac on-device model as one fixed inexpensive reader. The saved extraction has a domain vocabulary, which limits transfer. Question set and answer judgments are research annotations.
## Milestones Or Experiments
One frozen pilot. Compare message-level search rankings first. Separately compare answer behavior across unique evidence sets and a required-record control.
## Progress Log
2026-12-16 Verified input locations, message isolation, source span projector, FTS5 and local model access.
## Evidence Log
Local Python 3.12, Mac on-device language model available in a compiled probe outside the sandbox. No credentials.
## Decision Log
No development on held-out cases. Label by source IDs and allow explicit alternatives. Use a short fixed evidence window and report recall at multiple depths.
## Review Log
Checked isolated histories, answer-free queries, sealed evidence, reuse across opposite histories and manual response judgments. The local launcher reproduced the same comparison.md and reasoning.json byte for byte from saved answers, with archive cross-check. Eight focused tests, Ruff lint and format and Pyright passed in the worktree. No scope beyond the direct prototype.
## Blockers And Limits
The 27 messages form two alternative histories sharing 25 messages. Only one business and one question set. No deployment claims.
## Next Action
None. Level 1 investigation closed.

## Experiment checkpoint
2026-12-16 Frozen open questions ba296fe4810d34702fa655ecbbd94d42b3837c11a57713996bc99838aad3a650 and independent proof sets 5e35d36dee78819b1296b057b17d35431364bed17ec5e909a50d38ff5666309e before first search. One English question per request, two same-question pairs, no options or batch terms. All 27 observations enter retrieval. Saved A+C occurrence branch projected through original archive and citation checks. Fixed trace seal a1d9805469d98a273215c05a98cc61032c0ba2f07176baa514a727fd384a5e36. Four search arms yield 23, 24, 24, 25 complete proofs at six. No tuning on misses. Send up to six raw messages in chronological order to an isolated greedy local session. Deduplicate byte-identical packets across arms. Add an evaluator-only required-source control after sealing. Judge meaning separately by inspection against the frozen rubric. A fully evidenced response must additionally cite a complete proof path with valid, visible IDs. Citation coverage cannot prove entailment.

## Final evidence
2026-12-16 The screened projection contains 312 provisional mention occurrences, 53 links and 102 properties. Both forks are indexed separately. Source 10 is contextual rather than a required answer, and all 27 records occurred within six in each retrieval arm. The bundled projection was checked against the original archive. The script can repeat the cross-check using --archive.
On-device reader generated 117 replies plus one refusal across 118 distinct inputs. At the first refusal the Swift process stopped. Preserved the first 93, recorded that refusal explicitly and continued on the other 24 inputs. The runner now records that error directly and continues. No second attempt on the refused packet. Opposite histories sometimes produced identical input. Compare the shared reply with each separate target, preserving all 150 cells. The initial blind review export rejected these different targets. Adding the rubric to the review key fixed export without changing any search or generation.
Graded the anonymized reply list by inspection against the frozen rubrics. No content points for material unsupported extras, wrong scope or incomplete required answers. One reviewer. Results and reasons are in /private/tmp/memorii-vineyard-replay/message-search.wQ4ag9qA/comparison.md and judgments.json. Retrieval and answering have independent outputs. No new live provider cost.
## Outcome And Retrospective
At six the final arm retrieved 25 complete sets, versus 23 for full text. All arms only recovered two of the five three-record cases. Conditional on the same 25 complete reranked questions, the reader passed 11 in retrieved context and 18 with only required evidence. Reordering at three lost coverage. Causal and generalization claims are deferred.

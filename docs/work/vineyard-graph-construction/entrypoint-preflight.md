# Vineyard graph construction preflight

## Frozen identity

- Clean detached checkout was 695b4920c1163f03d6c4b029727e7c6a4e6f83e7. Approved Level 1 design file SHA-256 132d6131209ebf8d48d42d414e066841a755e84007b2635c33e9d54a1a012c99. Reviewed baseline is ab1fd1fd6e85d512dd3ef75fa09f6867f722295c. Frozen failure/entrypoint records are 08f6ed03c1183cc9492b48940d0cb7a325935900ac0783af3842d5b0a29aa25f and 52a36342167ae8cbb6d784356cb1ad46998b6419a5ce4509a9549f99ba4ae0e3.
- Original world files in evals/source_extraction/belief_worlds/world_drafts. SHA-256 vineyard_equipment_depot.json f5310e90dab202384fb4a48758b30983910f4db6410b323c02f8f37bd03b083d; vineyard_expected_graph.json 6e76fc243e4000fe299ad30016d285e99c18d7668c173d42ab7285133b0f18eb; vineyard_release_branch.json badd8c6e3b72f1134d7bc9d92d73c6b8dee8c5383c5aca3f95e3c430b654701e; vineyard_public_roster.json f5d444938e76c0c44e0d4a5318a03d90b5fd5ba5e2c9f426ac183eb6945cd1b4.
- Baseline 25 opening receipts, scope north-spur, prefix SHA-256 15c624840ac552cd6e509f6fdc0ab329049ef45d939c2ddf62a100841c6640e4. Both actual branch originals are revision 1 at 2025-08-13 09:00 PDT. Rosa's fern-wash-release-question text SHA-256 cd0e76269e8d15b869cbb0faa82f55dd783f602cc5e6570b7196b04ef2fb36ac. Ellis's ellis-signs-e41-release text SHA-256 c74d4fc905553dc7439c44aa091858e41519dc6850d0d532ccb77789b722b3ba. If additive envelope fields alter serialization, preserve original source digest and distinguish the new receipt serialization/checkpoint.
- Reviewed baseline /private/tmp/memorii-vineyard-replay/{live-booking-revision,stanza-vineyard-affiliation-reviewed}.json SHA-256 698989e02230ffbce4307e960e6e01ec1dee7f7b9a0d7a6f5c86966c5dbebc87 and fc2e44ce0f64fdef22fe1060b6a94481f945fcd8e9fc3cacfbf4c4bb53c164e1. Both graphs match at all three cuts on the baseline only. English config d24f5d55ee7a43c62f7d062aa7abe81943c2b77a85edb377cf8d820c115d1691. Bilingual direct contrast config a3a5d359d57957148700f3354a425977915cedc4687027f677dbf93be199799c. New artifacts need candidate code, source, branch receipt, reference, config, qualification/policy hashes and attempt bounds. Vineyard currently omits qualification/policy digests even though _Execution already records them.

## Normal caller and owner bindings

| Owner | Baseline path and required boundary |
| --- | --- |
| Trusted receipts | evals/source_extraction/belief_worlds/vineyard.py:63,93, _deliver/load_vineyard bind source/actor/class/origin, exact digest, scope and zone. Authored reply links are dropped and forward validation currently just requires the original prior text. Preserve authored bytes and attach separately bound versioned public attestation/context when needed. Only exact mapped quote content may inherit original version, span, origin and observation time; the forwarding act and unmapped text retain the wrapper attribution. |
| Direct caller | evals/source_extraction/run_belief_world_evals.py:311 _vineyard_report -> _Execution.run:138 and _session:118 -> belief_worlds/producer.py:178 make_session directly constructs BeliefAwareEntityExtractor at line 239 -> belief_worlds/replay.py:910 replay -> extract_source/resolve/assess -> _Consumer.consume. Opening is learned once and both isolated branches actually fork it. make_session's authorized messages are current tail only for branch runs. _Execution currently returns warm runs before checking authorization. Add a separate prior-context grant bound to the exact verified branch prefix/snapshot and check current authority before opening, fetching, assessment/admission and exposure; no warm leaks, equal cursor/time sibling reuse, or provider context. |
| Core behavior | memorii/memorii/core/semantic_ingestion/belief_entity_contracts.py SourceMessage and ExtractionResult:917; belief_entity_extractor.py:141,286,349,356 staged direct entrypoint and current source proof; belief_entity_reader.py:281 resolve_source; belief_entity_assessment.py:349 assess_resolved. Add empty-default typed source_evidence with exact occurrence versus independently typed attributed atom, modality, role, source span, time precision, scope, origin and per-field unresolved reason. Use existing qualified effects under scope and concrete proof. Maintain separate contextual/read-only and authoritative graph planes. |
| Replay and promotion | belief_worlds/replay.py ReplayGraph, _Reader:371, _Consumer:472/consume:871, replay:910. _Reader currently selects source observed time. Separate delivery cursor, monotonic host-known time, knowledge ordinal, immutable envelope/key/receipt, origin, scoped intent and lineage. Preview and atomically publish semantic groups under exact snapshot, grant, and prior proof. Other independently valid groups may proceed. Preserve separate exact retry and explicit local-only reassessment operations. |
| Independent evaluator | belief_worlds/vineyard.py:284 compare_vineyard. Baseline largely matches bare entity keys, card-only relation, missing unknown floors, question trusts graph_changed, and signed check accepts a self-consistent substituted receipt. Rebuild exact namespace, receipt, source, subspans, policy/roles, known/effective/observed time, history, and graph/context deltas from frozen data. Score B-22 prior, head and successor independently and keep original/frozen rows. _vineyard_report writes before the CLI unconditionally returns 1 at line 446; use actual required results for candidate success. |

## Freeze this direct test matrix

- Verified opening: preserve seven baseline nodes (including roster-bound North Spur), add B-23 and scoped E-42. Preserve inverse card relation, B-22/E-41, B-23/E-42, both B-22 times and specific retirement/replacement/lineage; 14 year-round and six seasonal count, equipment description, B-23 August 16 11:00 Juniper Bench under its own booking with no manufactured revision. Positive source supports own primary and secondary roles under verified date heading. Mutate heading/date/timezone, roles, asset, issuer, unrelated slot or copied clause. Preserve unrelated authorized B-22 if B-23 withholds. Byte-identical later B-23 preservation and other dependent reads must select applicable prior or expose exact withhold reason.
- Attributed opening: two distinct scoped Linh actors, separately attributed role/badge/handle mentions, no badge/alias/canonical merge from source text, scope/name/actor suffix or copied/late roster. Separate controlled independently authorized alias enrollment positive. Mo oily patch plus tentative seep, Hadi separate 11:30 dry inspection, one Rosa derivative forward: exactly two firsthand origins. Re-forward, missing and invalid original mapping, unmapped wrapper, source deletion and inconsistent times distinguish origin/time without settling earlier cause. Also Ellis/card policy, separate explicit 08:49 negatives, both booking party roles and conditional Linh 13:00 offer.
- Branch evidence: question must be exact, authorized and successfully analyzed, with populated applicable state and no authoritative mutation. B-22 Fern Wash 14:00 plus both explicit negative conditions and proven Ellis routing give pending at that cut. Missing/stale premises yield insufficient, never an implicit negative. Actual signed sibling is explicitly Fern Wash, Aug 16, E-41, JC-411; require unique matching active B-22 by scoped asset/card/customer/day and expressed time/ID agreement. Check atomic signed + matched only, exact witness and complete full diff. Deny same-day cross-customer Juniper Bench, same-day/customer ambiguous candidate, wrong day Aug 23, outdated/split/wrong actor/card/asset, false time/ID, incomplete group, short legacy asset/card-only. Independently supported asset/card-specific observations may remain. Never infer that signed prose stated 14:00, nor serials, E-42 release, staging, delivery, dispatch or a B-23 change. Baseline falsely passes Aug 23, Juniper Bench and legacy forms.
- Authority and differential controls: keyed complete results/empty vs denied, stale, incomplete, unavailable/malformed. Match exact prefix, requested key, authorized source version and scopes. Reject lookahead, extra rows, same cursor/time sibling, stale prior/source, revoked grants at every point, warm cache leaks and excess coverage. Design caps 32 items per delivery, eight spans/item, four granted prior deliveries, 4096 replay items; typed coverage limit and preservation of independent legacy effects. Ensure provider receives current message only and no extra call. Three confirmed failures permit native fallback, uncertain dispatch or true abstention do not.
- Retry and recovery: baseline exact initial B-22 retry reenters stages, advances cursor and rolls default view back to revision 1. Reject altered text or metadata under the same source identity before lookup, dispatch or state change. Exact accepted retry with current auth yields recorded original outcome without provider/cursor/watermark/vote movement; revision 2 remains current and explicit past cut returns revision 1. Genuine delayed receipt gets newer known coordinate with older observed/effective time, no resurrection. Explicit fresh-authorized withheld-group reassessment uses same original proof and bytes with current prior, no provider, original outcome or delivery rewrite, new knowledge ordinal only on admission. Exercise withheld -> eligible, retries before/after, repeated reassessment, denied/stale/superseded, partial publication interruption and independent siblings. Normalize dedup intent independently of current version/attempt and test no duplicate votes.
- Grader freeze: 24/27/38 opening denominators, 5 beliefs, 7 unknowns, 2 exact branches. Type support, comparator availability, per-row evidenced stage/reason, representation, verdict and forbidden. Missing vs unscored vs partial never imply pass. First five floors must be complete (patch cause, serial values, staging, substitute signer, E-42 release), remaining two stay explicit incomplete when deferred (finances/customer mix, outside footprint/legal name). Mutate only gold and retain byte-identical runtime output. Incorrect role, source revision/type, origin, cut, scope/egress, polarity/modality, time or premise must independently reduce verdict.
- Identity gate: .github/workflows/pr-gates.yml:156,181 Static Analysis already invokes required memorii.tools.identity_hygiene (aggregate at line 343), and scan_repository:1096 omits evals. Enroll exact affected runner/producer/replay/comparator/direct tests and typed structured supplement/emission sample, register every behavior-bearing path/field, semantic predicate/proof discriminator, status/reason, schema/type/fixture ID. Exercise M1, M2, M3, C2, R22, SIA-R22 in every new behavior-bearing surface; prove B-23, JC-411, BM25, actual schema/protocol versions, real compatibility/migration fixture and typed traceability round trip. No broad scan of authored fixtures or allowlist/workflow/new CI job. Changed source boundaries stay in direct prototype, replay, independent eval/supplement and direct tests/scanner.

## Focused commands

Run from the candidate checkout with the existing Mac environment. Imports were checked from this checkout using Python 3.12, pytest 9.2.0, Stanza 1.14.0, Pydantic 2.14.4. No test, native or live replay was started by this preflight.

```sh
export MEMORII_PYTHON=/Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/memorii:$PWD/evals/source_extraction:/private/tmp/memorii-vineyard-replay/native-deps"
"$MEMORII_PYTHON" -m pytest -p no:cacheprovider -q \
  evals/source_extraction/test_booking_revision_replay.py \
  evals/source_extraction/test_attested_equipment_records.py \
  evals/source_extraction/test_conversation_qualification.py \
  evals/source_extraction/test_conversation_proof_runtime.py \
  evals/source_extraction/test_belief_world_replay.py \
  memorii/tests/unit/tools/test_identity_hygiene.py
(cd memorii && "$MEMORII_PYTHON" -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json)
OMP_NUM_THREADS=2 \
MEMORII_STANZA_CANDIDATE_CONFIG=/private/tmp/memorii-vineyard-replay/pinned-en-es-stanza.json \
MEMORII_STANZA_ASSETS=/private/tmp/memorii-eval-open-assets-verified \
"$MEMORII_PYTHON" -m pytest -p no:cacheprovider -q evals/source_extraction/test_conversation_native_contrasts.py
```

The final test above uses direct controlled non-Vineyard claims as native EN/ES contrasts, with no other authored world run. Add new candidate tests to the focused suite. Native real Stanza and both canonical branch tails:

```sh
evals/source_extraction/run_belief_world_evals_native.sh \
  --world vineyard --language en --backend fallback --model gpt-6-luna \
  --config /private/tmp/memorii-vineyard-replay/english-stanza.json \
  --assets /private/tmp/memorii-eval-open-assets-verified \
  --output /private/tmp/memorii-vineyard-construction-reports/stanza-vineyard.json
```

Hand command for fresh live on the same frozen candidate, with the same exports. An interactive shell prompts for a hidden credential when OPENAI_API_KEY is absent. The archived live script hardcodes an old checkout and archive path.

```sh
evals/source_extraction/run_belief_world_evals_native.sh \
  --world vineyard --language en --backend live --model gpt-6-luna \
  --config /private/tmp/memorii-vineyard-replay/english-stanza.json \
  --assets /private/tmp/memorii-eval-open-assets-verified \
  --output /private/tmp/memorii-vineyard-construction-reports/live-vineyard.json
```

# Belief world runner entrypoint bindings

Level 1 preflight for `extraction_evals` at
`5397b2f49f72cfb5eec845d3c78bd3b5767834de`, with inherited dirty and
untracked extraction, fixture, and design files. Governing inputs are
`docs/design/belief_extractor_world_evals.md` and
`docs/design/belief_extractor_incident_graphs.md`. This is a pre-edit ledger,
so required world paths below remain pending candidate proof.

## production_entrypoint_bindings

| Requirement | Canonical trigger and composition root | Callsite and authority | Owner chain and terminal outcome | Proof / caller count | Status |
| --- | --- | --- | --- | --- | --- |
| Real proposal path | Existing direct comparison `evals/source_extraction/run_belief_extractor_evals.py:167` | `_make_extractor` at :106 builds bilingual `OpenGraphStanzaPack` manifests and `StanzaCandidateExtractor.from_packs`, selects model/SDK, and supplies qualification, policy, processing and egress callbacks. `main` constructs typed message at :186, calls `extract(source, EmptyGraph())` at :193. | `belief_entity_extractor.py:88` validates envelope and digest before dispatch. `extract_source` composes `StanzaOnlyRuntime` and `StanzaOnlyLunaTransport`, journals attempts, and qualifies source-bound candidates. `extract` at :231 runs `assess(resolve(extract_source(message), graph))`. Final typed diagnostics preserve actual producer and attempt bounds. | One executable caller, one separate controlled-test constructor. Existing controlled suite passes. | Existing one-note path. World mode must compose this class and these transport owners. If capturing the public stages once, prove equivalence under controlled input. |
| Authorized replay and incremental reads | New eval CLI, existing direct public class | `SourceMessage` in `belief_entity_contracts.py:43` carries exact text, digest, ID/revision, observed timestamp, scope, language/timezone and authenticated sender/source class, plus separately attested origin and occurrence. Authority supplies scoped processing plus current model/scope-bound egress permit. `EntityBeliefReader` at :294 opens `scope, as_of=message.observed_at`; it independently binds the runner's authorized immutable prefix cursor and observed cutoff. Snapshot expiry uses a separate injected run clock. Effective time remains an independent typed interval. | `belief_entity_reader.py:272 resolve_source` asks identity and proposition keys, validates typed scope/token/coverage (including nested evidence scope), and checks snapshot expiry before/after reads. `EntityLookupKey` includes name, distinguishing key, proposed type. `PropositionKey` is either exact predicate/value or value-independent slot and time. Audit exact keyed replies including complete empty rows. Keep ties ordered by cursor and siblings isolated. | Reader protocol has one real resolver call chain, whose current non-test reader is `EmptyGraph`. Existing tests cover stale/tainted/incomplete and exact key behavior. World fixture callers zero. | World reader and per-delivery terminal report pending. |
| Admission, receipts, provenance | New eval-only proposal consumer after real extraction | Pass `ExtractionResult`, original `SourceMessage`, matching snapshot and keyed audit. `SourceReference` omits source class and exact text; the result cannot replace the original envelope. `source_evidence` in reader :49 carries bound span and origin. Public trial pack selects unique language/predicate slot with `belief_entity_qualification.slot_orientations` consensus. One-note `belief_extractor_eval_fixture.rule_pack` is narrow and direct CLI's current `EvidenceRule` config enrolls staff, with zero correction actors. | Revalidate full source envelope before any retry; scope/expiry, complete keyed identity/proposition coverage, exact evidence, visible original/copy source, endpoints and version applicability before each atomic group. Bind prospective local references through stable discriminator and exact source occurrence. Add/attach/correct from actual proposals, keep historical versions and separate dispute provenance. Independent effect receipts exclude attempt and mutable version IDs. | Zero executable consumer callers. Existing `test_belief_aware_extractor.py:573 FixtureConsumer` is only a test handoff helper. | Eval-only state owner pending. No durable production writes, Hermes integration, migrations, or CI owner in scope. |
| Oracle separation, comparison and opening decision | New eval CLI scores after executing selected authorized deliveries | `evals/source_extraction/belief_worlds` contains three `*.opening.json` authoring snapshots and paired `incident-requests.json`/`incident-rubrics.json`. Catalog and cold-history authoring sources are `docs/design/belief_extractor_worlds.md` and `belief_extractor_world_histories.md`. Markdown has no executable meaning. Machine runtime deliveries/authority must be explicitly authored and compiled outside gold. | Bind plan keys to world/realization/mode/arm/lineage/prefix/delivery and produce one typed terminal row with outcome, attempts/producer, qualification, audit, admission/withholding, state and timing. Score independently against downstream expectations. Opening decision receives question, authorized current message and one typed scope/knowledge/evidence projection. Reference state is diagnostic, and ablation removes dependent claims, evidence and identity joins. | Zero world CLI/scorer/decision callers. Existing direct CLI report at :214 demonstrates mode, model, config/corpus/prompt digests, attempts kind, case results and latency, but covers flat notes only. | No executable world asset loader or ordered runner at baseline. A zero-caller decision entry remains pending wherever included in the selected slice. |

## Mapping and verification

- Searched `rg -n 'BeliefAwareEntityExtractor|belief.worlds|authored catalog'`
  over Python, workflow, and design files. Inspected the direct CLI, wrapper,
  all five `belief_entity_*.py` owners, fixture helpers, relevant tests,
  `.agents/PLANS.md`, project entrypoints and static tooling. No corresponding
  installed production entrypoint or required GitHub workflow was found.
- Controlled baseline from extraction worktree:
  `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=memorii /Users/nandaraghunathan/Code/Memorii/Memorii/.venv/bin/python -W error -m pytest evals/source_extraction/test_belief_aware_extractor.py -p no:cacheprovider -q`.
  Result: 124 passed in 4.11s. The cases cover extraction/binding/authority,
  keyed reads, orientation, attachments, correction, inference, expiry,
  evidence origin deduplication, and replay-only disposition. The
  `/private/tmp/ci-venv` interpreter fails collection on a Pydantic warning.
- Existing local native/live wrapper:
  `sh evals/source_extraction/run_belief_extractor_evals.sh fallback` or
  user-launched `live`. Defaults use
  `/private/tmp/memorii-qualified-eval-configs/stanza-only-profile.json` and
  `/private/tmp/memorii-eval-open-assets-verified`, both present. Docker socket
  inspection was denied in the current environment. Controlled evidence uses
  the SDK seam with no provider credentials, and supplies no provider-quality
  or native-fallback evidence.
- Repository field-aware identity command from `memorii/`:
  `python -m memorii.tools.identity_hygiene --root .. --allowlist ../.agents/identity_hygiene_allowlist.json`.
  Candidate adds focused eval tests and uses the applicable source checks
  before claims of local verification.

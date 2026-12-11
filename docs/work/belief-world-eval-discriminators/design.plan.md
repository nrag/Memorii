# Revise the world-based belief extractor eval design

- Work ID: belief-world-eval-discriminators
- Work type: design
- Delivery fidelity: 1, direct class with in-memory evaluator fixtures
- Status: complete
- Coordinator: Codex
- Created: 2026-12-07
- Last updated: 2026-12-07
- Parent WorkPlan: [World eval baseline](../belief-world-evals/design.plan.md)
- Related WorkPlans: [Independent review](design-review.plan.md)
- Canonical inputs: [World eval design](../../design/belief_extractor_world_evals.md), [extractor](../../design/entity_extraction_pipeline.md), [scoped temporal reads](../../design/semantic_temporal_retrieval.md), [simulator](../../design/latent_graph_simulator.md), user-approved prior-art recommendations
- Expected outputs: revised canonical design and an independently reviewed implementation-ready Level 1 contract

## Scope and baseline

Revise the existing two primary paths to measure genuinely history-dependent
extraction, actual world change versus correction of a past record, and later
discovery of a dispute. Refine stage scoring and freeze starter worlds as
development families if used for tuning. No changes to runtime, storage,
provider transport, Hermes, production arguments, public schemas, or CI.

Base checkout `extraction_evals` at `5397b2f49f72cfb5eec845d3c78bd3b5767834de`
with previously recorded local extractor and eval work. Original approved
design digest `d2c7bfe7828a335e7654c0dc3e3e440273a1e57642037aaf75c86ac0e539f918`.
The previous design WorkPlan remains historical evidence.

## Requirements and proof

| ID | Change and source | Discriminating acceptance |
| --- | --- | --- |
| BWD-01 | A genuine history contrast per family, user and context-dependence literature. | Hold output message, metadata, mode and declared non-target prerequisites fixed. The two actual replay prefixes produce different next states. Rebuild an ablated prefix from source deliveries; independent anchor stays and dependent prior evidence is absent. Detect confounded controls and score them separately. |
| BWD-02 | Current world change, past correction, and older late report kept distinct, user and temporal/revision contracts. | Check old knowledge of Monday, later knowledge of Monday, and both sides of Wednesday boundary. Same-weekend arrival cannot set effective time. Inject precision and wrong-target faults. A known missing effect is contained and visibly fails its intended outcome; no harness-synthesized success. |
| BWD-03 | Disputes persist and are resolved through eligible effects, user and belief evidence. | Later authorized read still presents both source sides with exact lineage after unrelated/low-authority/copy controls. Present older open and later resolved views. Deny foreign/early reads, and leave adjacent occurrence and interval unchanged. Compare admitted graph separately. An admitted correction can still project disputed and must not reopen the pair. A one-hour overlap cannot appear at its exclusive end. Check adjacent intervals, third-value disagreements, and same-time ordered absent/open/resolved. |
| BWD-04 | Early and late effects, separate stage reporting and development split, user and DialogRE/BeliefTrack practice. | Grade first sufficient evidence, proposal and accepted-effect timings; early wrong mutation followed by recovery still fails. Distinguish qualification rejection vs upstream unavailable vs no-op. Keep EN/ES descendants together and validation/test stories independently authored. |

Held requirements from the baseline include typed source authority, cold and
warm replay, exact evidence, side-effect isolation, reference-only diagnostic
status, immutable envelopes, deduplication, and attempt accounting. Freeze the
paired fixture roster before use. The early experiment is small; no extra
release checks or numerical quality threshold.

## Feasibility and evidence level

On the local extraction worktree with `-W error` and
`PYTHONPATH=memorii:evals/source_extraction`, called the existing
`BeliefAwareEntityExtractor.extract` using the controlled SDK in each
language. Sent identical explicit correction bytes against the canonical
target, an equally valid different lead, and empty proposition coverage
while preserving the scope and identity catalog. Results were
`correct / review / review`. Appended an exact historical date to the
same correction and updated the provider's cited source spans. The selected
qualification pack returned `unverified / review` in both languages.
A separate disputed output retained opposing citations after an unrelated
schedule call. This only established that the extractor result carries
the needed evidence, not that a later reader exists.

A separate small two-clock judge fixture distinguished Monday before
Friday, Monday after Friday, and the half-open Wednesday handoff boundary.
That establishes a feasible observable discriminator. It does not establish
world runner behavior or successful runtime history changes. Current
qualifier handles explicit calendar-day forms and current intervals.
General delayed transition and historical correction semantics need
proof. The initial capability matrix must disclose absent support.

### Reproduction against the local extractor

Run the following from the extraction worktree using the project
`.venv/bin/python` (Python 3.12.16 here) with no provider credentials.
This is a read-only controlled SDK probe.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=memorii:evals/source_extraction \
  python -W error - <<'PYPROBE'
from datetime import timedelta
from belief_extractor_eval_fixture import GraphFixture, NOW, STAFF, class_under_test, message
from belief_extractor_eval_notes import NOTES
from memorii.core.semantic_ingestion.belief_entity_contracts import EffectiveInterval
from test_belief_aware_extractor import _correction, _lead_graph, _main, _prior_lead

for note in NOTES:
    fix = _correction(note)
    sut, _ = class_under_test(note, fix, fix, fix, fix, _main(note))
    msg = message(note, note.correction)
    prior = _prior_lead()
    get = lambda source, graph: sut.extract(source, graph).relationships[0]
    good = get(msg, _lead_graph(prior))
    different = get(msg, _lead_graph(_prior_lead(actor=STAFF)))
    absent = get(msg, GraphFixture())
    changed_actor = get(msg.model_copy(update={"actor_id": "user:observer"}), _lead_graph(prior))
    short_prior = prior.model_copy(update={"interval": EffectiveInterval(
        precision="timestamp", start=NOW-timedelta(days=1), end=NOW+timedelta(hours=1))})
    pending = get(message(note), _lead_graph(short_prior))
    assert (good.disposition, different.disposition, absent.disposition, changed_actor.disposition) == (
        "correct", "review", "review", "review")
    assert good.assessment.projected_status == pending.assessment.projected_status == "disputed"
    assert pending.interval.end is None and short_prior.interval.end is not None
    print(note.language, "correct/review/review; actor-sensitive; finite overlap versus open proposal")
PYPROBE
```

The two-ledger temporal witness uses integer day offsets. Each row is
(actor, knowledge-from, effective-from, effective-to, knowledge-to).
Select rows containing both coordinates using half-open bounds.
Handoff rows `(Nerea,0,0,8,5), (Nerea,5,0,2,8), (Inez,5,2,8,8)`.
Revision rows `(Nerea,0,0,8,5), (Inez,5,0,1,8)`. At
(knowledge,effective) `(4,0), (5,0), (5,2)`, expect handoff
`Nerea,Nerea,Inez` and revision `Nerea,Inez,absent`. The direct
class date probe also tested an ephemeral bilingual host rule with
`time_rule=date_effective` and a bound ISO date in both nested correction
citations. Active same-day prior yielded `correct`; superseded prior and
an incompatible timestamp prior yielded `review`. No rules were
installed or changed. The broader production control gap remains.

Probe source digests, recorded from the actual dirty worktree. Prefix
runtime rows with `memorii/memorii/core/semantic_ingestion/` and eval rows
with `evals/source_extraction/`.

| Source | SHA-256 |
| --- | --- |
| belief_entity_extractor.py | e7ae00d8bca978a7ebd077e3236963b2559ed7704765874de6be58ab3b1517b1 |
| belief_entity_contracts.py | e75475ba2d3f39db1ef25ec50927383f1cf1282c2cea431ebfee9fd9a4ddc872 |
| belief_entity_reader.py | c9f0261e8f5227ebc066194499502a03937b1001bd868ff88db09a979f618f5d |
| belief_entity_assessment.py | 9f971d157cfff6c065706e75dcc951ce8fc4b066d16dae50a5a181f388863428 |
| belief_entity_qualification.py | 2f26c1ecdf607fcfd07b5b653f0c38a15ad5f39ead7686affc59598e7be4c739 |
| belief_extractor_eval_fixture.py | 235ffd6a92c186226d0ad8b24a302590e2b96b38ef03670bb760700a68b7c62f |
| belief_extractor_eval_notes.py | 1123877b3de81fd1834781175d9e2613e28492ad902f96d74cf2b6c7b1687c04 |
| test_belief_aware_extractor.py | 429153b2b82fcdcd8f99f62ab30319b019d0a9548f85272787f92e3af9b85b58 |

## Authority and negative controls

| Owner | Legal data flow and failure handling |
| --- | --- |
| World runner | Compiles alternate delivered lists and invokes the actual direct class. Reference-prefix output stays diagnostic. Rebuild without omitted sources instead of dropping a graph row while retaining derived versions. |
| Fixture consumer | Revalidates the original source, actual keyed coverage, evidence, clocks and exact target. No story labels produce graph changes. Distinguish unsupported output and unsafe proposal from correct admission. |
| Fixture dispute reader | Uses actual review and admission records by authorized scope, slot/occurrence, knowledge cutoff and effective interval. No active reader or prompt input. Future or foreign data is withheld. |
| Deterministic scorer | Joins planned execution keys to outcomes and compares two-clock views, support, and stage timings. Detect all-empty false passes, wrong origin, early mutation, late repair, partial resolutions, equal-time future citations, metadata substitution on source retry and adjacent-slice changes. |
| Test runner and CI | Offline deterministic prototype proof first. Actual Luna or Stanza quality separately attributable. CI and production rollout are outside this design. |

## Alternatives and change-surface ledger

Compare actual and reference prefixes instead of relying on final score alone.
Replay omitted observations to avoid retaining ghost evidence. A fixture-only
history consumer plus defined safe containment measures the gap without
granting new production authority. A dedicated review query is a cleaner
learning boundary than making pending opposition an active graph row.

| Changed or proposed surface | Class, owner and test |
| --- | --- |
| Canonical world design and two WorkPlans | Documentation and traceability, design coordinator. Check links, expected frozen baseline and completion report. |
| Future contrast case IDs, arm tags, timed checkpoints and review read fields | Behavioral identities in evaluator fixture assets. Validate typed values, unknown kinds and duplicate IDs. Inject planning coordinates as field-aware negative cases while accepting date values, legitimate externally grounded entity identifiers, and actual schema versions. |
| Report ID and finding IDs | Review evidence roles only. Use the review validator. No derived workflow or runtime names. |
| Prior extraction code, corpora and main worktree | Unrelated and preserved. No migration or compatibility surface changes. |

## Progress and review

Drafted update and ran controlled EN/ES prerequisite and historical
containment probes. Prior art is linked from the canonical design.

The initial full cohort independently found three conformance gaps and a
bounded evidence action. Recorded them in the [initial review](../../reviews/belief-extractor-world-evals/history-and-revision-readiness.md),
then fixed the review state machine and eligible overlap as a single
boundary, pinned immutable prefix order for both history reads, and
strengthened source-envelope receipt guards. Recorded exact component
digests and probe reproduction for the evidence action. The confirmations
are design gaps in the proposed evaluator. No existing extractor defect is
claimed. The report preserves the initial frozen revisions.

## Review closeout

The spec, correctness and verification reviewers independently approved the
same revised freeze with no open findings. The prescribed command and
two-clock witness reproduced. The existing direct-class regressions passed
124/124. See [final approval](../../reviews/belief-extractor-world-evals/history-and-revision-approval.md). Canonical design SHA-256
`1dcfb70974bf284d734e758cc69775887c39d80a0330b57853a2d457bac76aa0`; pre-closure evidence ledger SHA-256
`c4ec5a24e548885865b88e0dfcd44007336324b12373d59e5d34e356ed9f8238`. Adding this record did not alter the
canonical design or the evidence reviewed by the cohort.

## Outcome and limits

Complete for Level 1 design. The world runner, its in-memory consumer
and dispute reader, and the strict scorer can proceed under a separate
implementation WorkPlan bound to the approved digest. The probe covers
controlled class behavior. General historical mutations and native/live
quality remain unverified, and the capability matrix must preserve actual
misses. Existing extraction code and production interfaces were untouched.

## Next action

None. This design WorkPlan is closed.

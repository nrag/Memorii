# Audit source coverage of the opening entity graphs

- Work ID: belief-world-graph-source-audit
- Work type: investigation
- Delivery fidelity: 1, source-grounding audit of authored eval artifacts
- Status: complete
- Coordinator: Codex
- Created: 2026-12-06
- Last updated: 2026-12-06
- Parent WorkPlan: [Incident-opening graphs](../belief-world-incident-graphs/design.plan.md)
- Canonical inputs: [Opening graph design](../../design/belief_extractor_incident_graphs.md), [cold histories](../../design/belief_extractor_world_histories.md), [world catalog](../../design/belief_extractor_worlds.md), the existing opening graphs, and [parent review](../../reviews/belief-extractor-world-evals/opening-graphs-approval.md)
- Expected outputs: one immutable two-way audit report with a source inventory, concrete overclaims, and material missing history

## Review scope and completion

Targeted, read-only semantic review. For each world, freeze the exact
pre-incident prefix and compare in both directions. Require exact
source evidence in either corresponding language for a factual
assertion or an explicitly bounded inference. Distinguish real
semantics from missing citations, too-strong authority/modality,
unsupported time bounds, no runtime qualification and harmless
display labels. In the other direction, independently enumerate the
decision-relevant and world-definition facts, including reported,
conditional, completed, historical and explicitly negative states.
Classify omitted facts separately from deliberately untracked
observations, ordinary context and duplicate sources.

Do not change fixture or source documents. Complete when each world
has both review directions, reconciled direct source evidence,
structural counts tied to an exact freeze, and a validated durable
report. Production replay, changes to the graph ontology, provider
calls, Hermes and stored state are excluded. Use one targeted
independent cohort split by world, with the coordinator reviewing all
three and classifying findings. No design remediation or renewed
whole-design approval in this WorkPlan.

## Freeze

Base checkout `5397b2f49f72cfb5eec845d3c78bd3b5767834de`.
World eval design `75a21eb8aec6942430ebac65fa85fc8edff1fa76ad50eaf4a4d35e7f6dfcd478`.
Opening graph design `6d8fdfd584eeb8ab5b5e879695b045e5c07f97d05dec51ac9c7045e924ca1d3c`.
Meridian `47eee78b628fa2dfae86f623ad5bbafe1e6032812dd15f0ff3fbfc95f2f35bc7`.
Larkspur `0a230dfd7d2074685ad7f92affb6c5ba65a21a2c480a085046be02b611e71ada`.
Harborlight `3f3b8314e2b42205f33d44c5f20072dde7d9d683a0300c4a64a953f9319493e6`.
Cold history `b56eccfbdf1c8158afef33aa70ea59a5957123bc65c3e1696d068188858c11ca`.
Catalog `1b4ac6bb40ccd5cdd6c04b4db1788e33884e8d874f27f73876e9fa7787344fc7`.
The original structural approval remains an independent historical artifact.

## Outcome

Three independent reviewers audited Meridian, Larkspur and Harborlight
in both directions on the frozen source and fixture inputs. The
[validated audit](../../reviews/belief-extractor-world-evals/opening-graph-source-coverage.md)
has SHA-256 `31199ed5e3b284037a156d58fc875558a70f785dcee80e3ce4f4c021f371029b` and records concrete entailment and coverage findings and all 28 wholly
unreferenced source pairs. The coordinator independently inspected all
137 authored claims and checked all pre-cut sources and reference
hashes. Exact documented structural preflight passed. Keep the
findings separate from runtime qualification. The disposition is
changes required for use as a semantic reconstruction reference.

## Next action

None. This investigation is closed. The report is the input to a
separate design/authoring correction and targeted re-review.

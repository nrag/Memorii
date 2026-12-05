# Production extraction evaluation runner

- Work type: testing
- Delivery fidelity: Level 2
- Status: complete
- Parent: governed-luna-stanza-recovery.implementation.plan.md

## Objective and contract

Run the frozen 50-note bilingual graph dataset through the installed Hermes
entrypoint, production Luna dispatch, normalization, and writer. Run a
separate offline mode that forces three retryable failures and invokes the
production Stanza fallback. Record per-note attempts, validated proposal
relationships, exact citations, and committed graph changes, alongside
English and Spanish scores. The live mode obtains the key through hidden
Terminal input and the offline mode makes no network requests.

## Evidence

The existing component evaluation scores 50 notes but does not attach a
writer. The existing installed integration test proves one ownership fact.
This runner connects the full corpus to the installed path.

The installed-wheel offline run processed all 50 cases with the production
Stanza fallback, three scripted SDK errors whenever a single-segment case
reached that boundary, and no network access. It recorded 96 SDK attempts,
two exact relationships, three exact typed entities, two committed claims, and
18 source-alignment failures before any dispatch. The report has SHA-256
`6fca731699e9f43d3447b32089a0a2d2ff489af8445a6e42c98f0e4ad9159b8f`
and is stored in the user's production-extraction output directory. Its
provider errors are scripted and provide no live Luna quality evidence.

Two focused Docker tests passed for the live-mode production transport with a
controlled response and for recording a failed production case. The final
changes after the full fallback run make hidden prompt warnings fail closed
and add report metadata. They do not change fallback scoring. Live provider
quality still requires the user's key entered directly into the Terminal.

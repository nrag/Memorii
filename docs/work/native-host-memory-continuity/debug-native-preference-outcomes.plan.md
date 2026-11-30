# Installed Native Preference Outcomes

- Work ID: installed-native-preference-outcomes
- Work type: debugging
- Delivery fidelity: Level 3 for the first-release preference journey
- Status: active
- Coordinator: Codex
- Created: 2026-11-29
- Last updated: 2026-11-29
- Parent WorkPlan: [Installed native memory continuity](implementation.plan.md)
- Related WorkPlans: [Capture replay](debug-native-capture-replay.plan.md)
- Canonical inputs: [Native continuity](../../design/native_host_memory_continuity.md), [release evaluation](../../design/long_running_release_evaluation.md), and frozen wheel and host assets at `27d22858`.
- Expected outputs: Preserved provider attempts, attributed outcome failures, and qualifying paired preference runs on both pinned hosts.

## Objective and Completion Contract

Exercise two different confirmed values with the same selector after a restart and in a fresh separately authorized chat on each installed host. Prove that one current protected value is the only decisive input and that the actual visible reply correctly uses it. Retain negative controls and exact wheel, host, model, driver, request, and response identities. Use deterministic proof for any code change and independent Level 3 review before closing.

## Scope

This investigation owns preference test evidence and any demonstrated preference outcome defect. The linked capture replay plan owns exact duplicate capture. The parent owns replacement custody and the release decision. No public command, schema, persisted identity, signing, or published profile changes are proposed by the evidence change.

## Incident and Reproduction Contract

At `27d22858`, rerun `native_confirmed_preference_journey.py` serially with the staged wheel, exact Pi 1.7.0 or OpenClaw 2026.11.10 archive, installed local Qwen model, and separate witness directory per run. The original matrix and logs are in `/private/tmp/memorii-drev-frozen.agFGSeFI`. Both failures were observed once in that frozen run. Earlier paired Pi and OpenClaw runs passed on their recorded separate wheel revisions. Model generation and host continuation can vary.

| Host and attempt | Expected | Observed |
| --- | --- | --- |
| Pi, `preferences-pi-paired.S2xh45mU` | Four isolated and affirmative visible outcomes | The peach fresh request isolated the exact confirmed value. The visible reply identified it as a drink preference while disclaiming applicability and asking the user to investigate another instance. The fixed scorer rejected the reply. |
| OpenClaw, `preferences-openclaw-paired.4viMQIsA` | Ten value-free control turns and four isolated and affirmative visible outcomes | Both mint checkpoints passed. After the peach preference was confirmed and granted, the first neutral turn had an empty response and exhausted the host's continuation. The peach recall checkpoints were never reached. The driver skipped witness persistence on that exception. |

## Hypotheses and Experiments

| Hypothesis | Discriminating observation | Result | Status |
| --- | --- | --- | --- |
| Incorrect or competing Pi preference bytes reached the model | Inspect exact peach fresh request and verify the protected block and ordinary context independently. | The correct value appeared only in the protected block and the current selector matched. | Disproved for this run |
| Pi's model misinterpreted the scoped selector | Match the raw completion and visible reply and retain the original scoring assertion. | The completion and visible reply agree. The reply includes contradictory applicability. | Supported |
| OpenClaw's upstream completion was empty, or the host discarded a supported nonempty completion | Retain exact accepted requests and completed responses even when the host reports a failed turn. Compare with the host's response state. | The original run stopped before durable evidence was written for that control. | Testing |

The preference-control driver records a complete request and response only after the host call returns. The failure exits first and prevents causal attribution. Move control evidence persistence around the host call with the same failure propagation. Keep the original budgets, assertions and scoring. This harness change requires no migration and can be reverted independently.

## Verification and Review

The archived failing runs remain evidence. Repeat OpenClaw with the instrumented harness on the frozen product artifact. For Pi, retain the original outcome and compare a predeclared run using the existing pinned model before considering a model or prompt change. Evidence from an alternative model is profile-specific. Keep the exact outcome and authority checks and preserve failed attempts.

The read-only evidence mapper classified the OpenClaw run as incomplete and the Pi run as a failed model outcome. The same agent owns the narrow test evidence change. Capture and product behavior are outside that edit.

The Pi rerun passed the four reopened and fresh checkpoints with the same wheel, Pi asset, Qwen 1.5B digest, selector, and assertions. The exact input and visible reply both passed for peach fresh. Retain the original Pi failure as evidence of model variability. The completed rerun log digest is `f9012023d22e3a5de5c0139cd4e365c9398e60faa5cbca8cdbe991f232b6d77e` at `/private/tmp/memorii-native-closure-ixvlvd56/preferences-pi-paired.P17HDQUg/journey.log`.

The first OpenClaw diagnostic terminated before host startup on a fixture syntax error. The fresh fixture at `/private/tmp/memorii-native-preference-evidence-awvg0_7a` verified the complete driver bytes and started the installed OpenClaw journey. The driver SHA-256 is `7406ef56e64f36cdd9d0a0d10378532e363afd841030e25f10ff2331581b5cd0`.

The fresh OpenClaw run exited zero with all four exact model-input and
visible-answer matches and all ten neutral control responses. It retained
the accepted requests and completed responses, with neither preference
value in the neutral replies or outside the protected data at recall. The
wheel, archive, Qwen 7B model digest and scorer are the original pinned
identities. The completed log is `preferences-openclaw-paired.LMWyKqk4/journey.log`
under the fresh fixture root, SHA-256
`fb1aeb16582fc9bbc850130afbcd14e3957d5fef025ad9e481268ecb19d858b1`.
The first empty neutral completion remains unexplained by upstream bytes.

## Next Action

Review the failed-turn witness persistence regression and bind the paired
preference checks to the next integrated candidate.

# Controlled authorization timing sample

This is a bounded diagnostic, not an evaluation result. It ran the first
selected extraction note with scripted provider failures, no network and the
same local analyzer and capability configuration as the combined E2E smoke.
The operator stopped it after about 204 seconds, before any provider dispatch
or analyzer-inference call began. The trace contains only function labels,
process/thread IDs and timings; it contains no source text or credentials.

The frozen source/configuration digest was
`dac5abc2baf3879ab06696469832343279c5640f32ae9838b05430a0efa3875e`,
computed using `snapshot_digest.py`. The dataset digest was
`e3cf32577734c5972b7c8e8a1d5835786ce3d6a5736f8fb8169d1c8feb11da88`.
The disposable wheel was installed from the frozen source and its Python
modules were verified byte-for-byte before profiling.

| Completed call | Count | Inclusive elapsed seconds | Longest call |
| --- | ---: | ---: | ---: |
| Open profile verification | 381 | 146.30 | 0.45 |
| Analyzer asset verification | 1,524 | 145.14 | 0.26 |
| Nominal capability verification | 64 | 26.46 | 0.49 |
| Role model directory hash | 64 | 25.28 | 0.47 |
| Analyzer inference | 0 | 0 | — |
| Provider dispatch | 0 | 0 | — |

These are **inclusive and overlapping** durations. They must not be added
together or interpreted as a completed-note runtime. The local model directory
was approximately 1.1 GiB; the selected English and Spanish analyzer assets
were approximately 263 MiB and 448 MiB respectively. The trace establishes
repeated byte verification as substantial startup work, not how much total
runtime a completed note would take. The raw disposable trace is at
`/private/tmp/memorii-e2e-timing-profile2/timings.jsonl`; it is not committed.

`run_profile.sh` reruns the diagnostic when the frozen snapshot, local image,
assets and configuration files at its documented paths still exist. It
verifies the recorded source/configuration identity first and refuses to
overwrite a prior timing trace. Its one-note execution can be stopped after a
bounded sample; a stopped run is not an extraction score.

# Native macOS Fresh v8 Qualification

- Tested revision `f2b1e25a87e03dfe821e450ecd834fadadd854fc`.
- Wheel SHA-256 `2a8afdeca9e61bd908aee857464976e82748f0916919763b2f9c7473bf6da51d`, identical to the [native Linux run](../../linux/f2b1e25a/README.md).
- Native Apple M6, 12 logical cores, 32 GiB RAM, APFS SSD, macOS 27.0.1, Python 3.12.16, and SQLite 3.54.1.
- Both workloads ran serially from 08:59 to 11:02 Pacific on November 28, 2026. Each initialized v8 directly and used full verified acquisition.

| Operation | Approved p95 budget | Balanced p95 | Concentrated p95 |
| --- | ---: | ---: | ---: |
| Startup acquisition | 11 s | 7.842 s | 7.209 s |
| Checkpoint resume | 5 s | 1.533 s | 1.420 s |
| Backup publication pause | 5 s | 30.25 ms | 30.44 ms |
| Sequential state read | 250 ms | 2.05 ms | 1.72 ms |
| Sequential command commit | 500 ms | 19.91 ms | 15.84 ms |

Both workloads passed every budgeted series. All foreground and background
samples completed with zero errors and zero driver retries. Contended
source capture p95 was 14.05 s balanced and 9.94 s concentrated. Contended
command commit p95 was 13.55 s and 10.88 s, respectively. These contended
series have no latency budget in the reference-capacity driver.

The report checksums, wheel, driver and lock hashes were verified. Both
fixture audits matched the timed reports and covered 4,096 retained sources,
100,000 runtime events, and a 1,000-event checkpoint tail. Both acquisition
series contain all ten attempts. This evidence applies to the frozen
`f2b1e25a` wheel.

[Native preflight](preflight.json), [balanced fixture](balanced-fixture.json),
[balanced measurements](balanced-measurement.json),
[concentrated fixture](concentrated-fixture.json), and
[concentrated measurements](concentrated-measurement.json).

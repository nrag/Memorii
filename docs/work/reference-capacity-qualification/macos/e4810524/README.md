# Native macOS fresh v8 qualification

Both workloads passed on `e4810524d536e2d9e29a00eec3f222d7313c58f4`
with wheel SHA-256
`2d79580dee8941072c2c9c84ccff2d3c5483ed6fe07d2e0ee5a608fc0cf503c4`.
They ran serially on a native Apple M6 with 12 logical cores, 32 GiB RAM,
APFS SSD, macOS 27.0.1, Python 3.12.16 and SQLite 3.54.1 and finished at
10:07:50 UTC on November 29, 2026.

| Operation | p95 budget | Balanced p95 | Concentrated p95 |
| --- | ---: | ---: | ---: |
| Verified startup acquisition | 11 s | 6.216 s | 6.614 s |
| Checkpoint resume | 5 s | 1.366 s | 1.228 s |
| Backup publication pause | 5 s | 29.26 ms | 31.87 ms |
| Sequential state read | 250 ms | 1.17 ms | 1.42 ms |
| Sequential command commit | 500 ms | 11.62 ms | 13.13 ms |

All foreground and background samples completed with zero errors and zero
driver retries. The separately reported contended p95s were 8.36 s and
8.30 s for source capture, 8.74 s and 8.42 s for command commit, and
3.83 s and 3.90 s for state reads, in balanced and concentrated order.

Report hashes and fixture digests were verified. Each fixture initialized
v8 directly with 4,096 retained sources, 100,000 runtime events and a
1,000-event checkpoint tail. Both verified-acquisition series include all
ten attempts.

[Preflight](preflight.json), [balanced fixture](balanced-fixture.json),
[balanced measurements](balanced-measurement.json), [concentrated
fixture](concentrated-fixture.json), and [concentrated
measurements](concentrated-measurement.json).

Separate functional rehearsals on the same Mac used the frozen wheel and
the released candidate archives for Pi 1.7.0 and OpenClaw 2026.11.10.
Node 26.13.1 ran the actual pinned hosts after `npm ci` with lockfile
integrity checks and dependency scripts disabled. The container rehearsal
scripts were adapted for isolated application directories and unused local
ports. Functional assertions stayed the same. Both exited zero and proved
signed capture, restart recall, and revocation on fresh unregistered
managed stores. See the [Pi log](pi-host-journey.txt) and
[OpenClaw log](openclaw-host-journey.txt).

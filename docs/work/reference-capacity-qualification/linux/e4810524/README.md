# Native Linux fresh v8 qualification

Both workloads completed on `e4810524d536e2d9e29a00eec3f222d7313c58f4`
with wheel SHA-256
`2d79580dee8941072c2c9c84ccff2d3c5483ed6fe07d2e0ee5a608fc0cf503c4`,
identical to the [native macOS wheel](../../macos/e4810524/README.md).
They ran serially on a dedicated PhoenixNAP bare-metal Xeon E-2276G
with 12 logical cores, 64 GB RAM, Ubuntu 24.04 and local ext4 NVMe.
The runner used Python 3.12.16 and SQLite 3.53.1. Both completed by
12:43:31 UTC on November 29, 2026.

| Operation | p95 budget | Balanced p95 | Concentrated p95 |
| --- | ---: | ---: | ---: |
| Verified startup acquisition | 11 s | **11.043 s** | **11.054 s** |
| Checkpoint resume | 5 s | 2.805 s | 2.795 s |
| Backup publication pause | 5 s | 43.84 ms | 44.83 ms |
| Sequential state read | 250 ms | 3.01 ms | 3.09 ms |
| Sequential command commit | 500 ms | 25.60 ms | 24.61 ms |

The startup overages were 42.72 ms and 53.61 ms. Every other budgeted
series passed. All foreground and background samples completed with
zero errors and zero driver retries. Separately reported contended p95s
were 22.10 s and 22.16 s for source capture, 22.75 s and 23.11 s for
command commit, and 10.76 s and 10.73 s for state reads, in balanced and
concentrated order.

Transfer and report digests verified. Both platforms used the same wheel,
measurement and profile driver bytes, runtime lock, and builder lock.
Each fixture directly initialized v8 and contained 4,096 retained sources,
100,000 runtime events and a 1,000-event checkpoint tail. The fixture
audits matched their corresponding timed reports. Each startup series
includes all ten attempts.

After timed work, a distinct Linux UID could read a control file in the
same test parent but was denied access to the private SQLite, WAL and
SHM files. The installation and partition were mode 0700 and the three
SQLite files were mode 0600. The [permission report](second-uid-permissions.json)
binds the result to the same installed wheel.

[Preflight](preflight.json), [balanced fixture](balanced-fixture.json),
[balanced measurements](balanced-measurement.json), [concentrated
fixture](concentrated-fixture.json), and [concentrated
measurements](concentrated-measurement.json).

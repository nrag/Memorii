# Exact release qualification

State partial. Requirement REL-06.

Freeze the reviewed implementation after the earlier milestones. Run the
current deterministic, host, installed-package, CodeQL and live component
gates. Measure both fresh default-v8 workload distributions on dedicated
native Linux and macOS SSD. Preserve separate staged-upgrade evidence.
Bind signed artifacts, dependency results, restore and rollback outcomes,
runner metadata and check status to the candidate and reconcile independent
whole-branch reviews.

The reference driver now has an explicit fresh-default v8 check and labels
fixture origin. The dedicated workflow requires that check for both profiles.
The repository runners inventory returned no registered runners with the
qualification label on 2026-11-27. The owner authorized a disposable
PhoenixNAP runner under a $10 total cap. Both
[fresh-v8 Linux workloads](../../reference-capacity-qualification/linux/f2b1e25a/README.md)
completed on `f2b1e25a`. Balanced passed. Concentrated missed the approved
11 s startup p95 gate by 47.36 ms. The release owner accepted that measured
overage on November 28, 2026. The runner and billed IPv4 are gone.
The [fresh-v8 macOS workloads](../../reference-capacity-qualification/macos/f2b1e25a/README.md)
passed on the same wheel at 7.842 s and 7.209 s startup p95.
Every other budgeted series passed on both platforms and all samples
completed without errors or driver retries.

The current branch contains installable code changes after `f2b1e25a`.
Bind these measurements to that exact wheel. A later selected release wheel
needs its own capacity evidence. Installed operator, host and replacement
recovery acceptance, signed artifact provenance, and independent final
review remain open under the governing release design.

The reference driver and measured-capacity suite passed 38 deterministic
tests. The live component design preflight passed on the local checkpoint.

## Active custody candidate

The frozen code revision is `e4810524d536e2d9e29a00eec3f222d7313c58f4`.
Its wheel SHA-256 is
`2d79580dee8941072c2c9c84ccff2d3c5483ed6fe07d2e0ee5a608fc0cf503c4`.
A clean installation selects v8 and passes all 60 installed recovery and
operator checks, including the public Hermes callbacks and both semantic
successor variants. The exact pinned Pi and OpenClaw host archives pass
functional capture, restart recall and revocation in Linux ARM64 validation
containers and directly on native macOS with Node 26.13.1. The native
rehearsals used the unchanged archive bytes, lockfile dependencies,
isolated application state, local ports, and the same stub provider and
functional assertions. These are the unregistered managed operator
journeys. They do not establish a latency bound or fresh registered serving.

The frozen installed wheel also passed the macOS inherited-ACL test and
all 27 backup-fence and staged raw-payload upgrade checks with warnings
treated as errors. The [independent PR review](../pr-review.plan.md) found
that the installed primary reports ready after custody registration but
cannot acquire a serving lease, and that the installed backup refuses
registered installations. These are separate from the passing replacement
rehearsal and the unregistered backup tests.

The runtime lock and audited Pi/OpenClaw archive bytes are identical to the
preceding candidate. Its Python runtime, Pi and SDK dependency audits
reported no findings. OpenClaw reported 16 moderate findings and no High or
Critical findings. SBOMs and package digests are staged with the exact
wheel. Artifact signing and a signature-verified consumer install remain
open.

[PR Gates](https://github.com/nrag/Memorii/actions/runs/46242818316) and
[live component certification](https://github.com/nrag/Memorii/actions/runs/46242873621)
run on the frozen commit. Package Smoke, CodeQL, both Benchmark Contract
checks and Unit Test Shard 5 passed. Unit Test Shard 4 exposed a stale
Hermes collection-count assertion after the sixth product rehearsal was
added. All 21 tooling-configuration tests passed with the fix. Commit
`c61dfadd` changes only that assertion. Unit Test Shards 2 and 3 exposed an
untyped retained-submission fixture without the identity needed by the
commit fence. Commit `164d16c2` uses the canonical record and passes all
three revoked-grant cases locally. The measured wheel, locks and capacity
driver remain from the frozen commit. Live jobs failed preflight because
the repository has no approved model configured in `MEMORII_LLM_MODEL`.
No live provider result was produced. The remaining jobs were canceled
pending the approved model. The same wheel is staged on the dedicated
Linux SSD runner and native Mac. Both passed preflight and started balanced
measurement. Both [native macOS workloads](../../reference-capacity-qualification/macos/e4810524/README.md)
passed on the exact wheel. Verified startup p95 was 6.216 s balanced and
6.614 s concentrated. Every budgeted series passed with zero foreground or
background errors and zero driver retries.
The default Ubuntu repositories timed out on Linux and the provider
mirror had incompatible development packages. The retry uses the
Princeton mirror with Ubuntu's archive signing key. System dependency
installation and preflight passed. The runner started the balanced fixture
on the original wheel and lock hashes. The earlier Linux exception applies
to the separately measured `f2b1e25a` wheel.

Both [native Linux workloads](../../reference-capacity-qualification/linux/e4810524/README.md)
completed. Verified startup p95 was 11.043 s balanced and 11.054 s
concentrated, over the 11 s target by 42.72 ms and 53.61 ms. Every other
budgeted series passed with zero foreground or background errors or
driver retries. Checksums confirmed the matching wheel, locks, and drivers
on both hosts. The exact Linux wheel also passed the second UID permission
check against its SQLite, WAL and SHM files. The portal login expired
before teardown. The browser was handed to the owner for authentication
so deletion and IPv4 release can be verified.

[Durable Storage Integration debugging](../debug-durable-storage-gate.plan.md)
owns the hosted deadline investigation. Commit `f48ae643` adds diagnostics
while retaining the existing test selection and job deadline. Its Linux
run passed all 102 tests. The three oldest archive proof and succession
cases account for most of the test wall time. Commit `164d16c2` also
changes only a test fixture, so the wheel inputs are identical across both
hosted runs. The [gate at `164d16c2`](https://github.com/nrag/Memorii/actions/runs/46245313369)
reconfirmed Durable Storage Integration, both Benchmark Contract checks
and Unit Shards 4 and 5. CodeQL completed with no open alerts on PR #126.
Package Smoke rejected the changed diagnostic workflow because the
installed-proof manifest still pinned its old bytes. Commit `358a3a9a`
updates that workflow digest and the enclosing manifest digest. All
1,994 paths in the updated manifest verify locally. The wheel inputs
remain identical. [Package Smoke](https://github.com/nrag/Memorii/actions/runs/46248346803/job/141300550422)
and [CodeQL](https://github.com/nrag/Memorii/runs/141300705067) passed at
`358a3a9a`.

The 20-minute hosted storage job timed out again after the three long
cases finished. The final CI-only changes allowed 30 minutes, aligned the
job timing inventory, and removed the temporary periodic stack trigger.
[PR Gates on `5a242dde`](https://github.com/nrag/Memorii/actions/runs/46255854128)
passed all required jobs and both aggregates. [CodeQL](https://github.com/nrag/Memorii/runs/141324322500)
passed on the same head. [All 60 hosted jobs on documentation-only
`29dcfe1a`](https://github.com/nrag/Memorii/actions/runs/46259564876)
also completed without failures. The wheel still comes from `e4810524`.

The required host-hook grid has no installed native driver. The capacity
driver measures storage directly, and the functional host journeys do not
collect the required latency and unrelated-history grid. Catalog browse
and inspection also lack this grid. A separate managed publisher can
invalidate the reader's cached verification tuple and trigger a full
v8 materialization check under the publication fence, including unrelated
fact payloads. The scoped catalog counters do not account for that outer
work. These release conditions remain open.

The next action is to verify removal of the Linux runner and billed IPv4
after the owner authenticates to the portal. Release approval also
requires a scope disposition, the approved live model and project signer.

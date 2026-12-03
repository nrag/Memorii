# PostgreSQL MessageStore Level 2 Approval Record

| Coordinate | Value |
| --- | --- |
| Date | 2026-11-29 |
| Branch | `codex/message-store-metadata-replay` |
| Commit | `107234e90745341d77718e01aacf4dfa2c39462b` |
| Tree | `266b98c70602e479f67fc475618964b065d9a8cb` |
| Installed wheel SHA-256 | `cb20c8c65f272656dfc977a93441b30c69f2f5e8ca048ec2e9bb0a3a439dde30` |
| Local stack | Python 3.12.16, PostgreSQL 15.20 data and control, SQLite 3.54.1 |
| Level 2 disposition | Approved on the frozen wheel |
| Combined installed gate | 9 of 9 passed, exit 0, 414.701 seconds |

The clean candidate is in `/private/tmp/memorii-current-body-replay.0eQN0A`.
The source and installed wheel received the three independent reviews at the
same revision. Reviewers verified byte parity across all 1,963 installed
package files. Proofs used synthetic messages, a controlled gateway, and
disposable local databases. VirtualEmployee stays on ScyllaDB and staged
SQLite v8 remains on its existing track.

## Installed evidence

| Finding | Result on the frozen wheel |
| --- | --- |
| DREV-432 | Passed current restore grants, both activation cuts, current independent workspace denial after pre-disable restore, exact retry, and sibling-workspace availability. |
| DREV-433 | Passed SQLite and PostgreSQL notice settlement, accepted and definitively closed effects, ambiguous and malformed owner outcomes, and overlapping extraction. |
| DREV-435 | Passed canonical transcript reads, writes, edits, and notice dispatch during a real PostgreSQL lexical lock. Search recovered with current matches after release. |
| DREV-436 | Passed multiple native assertions from one body, exact owned spans and gateway receipts, native abstention, origin deduplication, public and private evidence, audience-scoped disagreement, and authorized support dropping from two to one to zero on withdrawal. |
| DREV-437 | Passed the installed generic host and native validator, altered presentation refusal before gateway dispatch, deployment revocation checks, and the signed v2 inventory, byte vectors, and root validation. |
| DREV-438 | Passed exact-head and older-snapshot restore with the original authenticated tail and current bodies, missing or changed bodies, alias and retry behavior, withdrawal, current workspace denial, history isolation, pending activation refusal, and early deletion and order reservations. |

The installed tests also passed the namespace-bound grant denial and injected
pre-SQL connection recovery on both PostgreSQL endpoints. PostgreSQL v2 starts
in a fresh namespace for Level 2 testing. Compatibility with the feasibility
journal is outside this candidate's contract.

## Independent review

- Requirements verified the scoped behavior case by case. The lane kept the
  combined gate open until a complete run passed.
- Correctness approved the scoped Level 2 behavior and found no remaining
  P1/P2 issue.
- Verification confirmed the later complete native PostgreSQL run on the
  original wheel and reviewed the fixture adapter. The original test selection,
  runtime roles, SCRAM, row security, and real restore tools are preserved.

`remaining_validated_p1_p2: []`

The archived `memorii-message-store-postgresql-107234e9-installed.log`
passed eight of nine cases. The native-support case exhausted both connection
attempts to the disposable PostgreSQL control endpoint before SQL. A
focused rerun in `memorii-message-store-postgresql-107234e9-native.log` passed that
same case and three signed registry cases on the identical wheel, with libpq
encryption negotiation disabled for synthetic loopback. Together the two runs
passed all nine cases. The archived freeze record at
`/private/tmp/memorii-postgresql-approval.RapK0w/freeze.md`
retains the exact commands, earlier failures, and wheel location.

A second full run in `memorii-message-store-postgresql-107234e9-loopback.log`
used the same wheel and loopback settings as the passing focused run. It
passed native support and signed replay. The interrupted-effects case exhausted
both control connection attempts before application SQL while rechecking
source authority on recovery. That exact case passed in the first full run.
Both full runs exited 1 with eight of nine cases passing.

## Combined gate closure

The archived published-port trace in
`memorii-message-store-postgresql-107234e9-published-port-trace.log`
recorded two control connections that reached PostgreSQL without completing
authentication. The Docker exec relay run in
`memorii-message-store-postgresql-107234e9-relay.log`
bypassed published ports and still hit a pre-SQL timeout in native support.
The instrumented run also recorded a separate fail-closed native recovery
refusal. Its immediate cause remains unproven. The Docker-based setup's
repeatability remains unresolved.

The complete installed run in `memorii-message-store-postgresql-107234e9-native-full.log`
passed all nine cases in 414.701 seconds with exit 0. Each journey used fresh,
direct native PostgreSQL 15.20 servers on loopback for data and control. The
fixture adapter starts private clusters, preserves SCRAM and row security
for application sessions, and uses the real native PostgreSQL tools for
database backup and restore. The tools printed path-discovery messages because
the fixture launches explicit binaries whose basenames are absent from PATH.
Their exits and server records confirmed that every backup and restore ran.

The wheel digest and all 1,963 installed package files matched before and
after the run. The source checkout remained clean. The archived debugging
WorkPlan at `docs/work/virtualemployee-integration-approval/postgresql-connection-debug.plan.md`
and native freeze record at `/private/tmp/memorii-postgresql-transport.knTmmy/native-freeze.md`
retain the exact environment, probe results, commands, and fixture digests.
The passing combined run closes Level 2 approval on this revision.

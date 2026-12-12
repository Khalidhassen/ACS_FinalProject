# Coordinator revision 2 — Helgrind compatibility

The uploaded main-launch output stopped in `selftest_a4.py`, before calibration
or main collection. It contained 104 instances of:

> pthread_cond_{signal,broadcast}: dubious: associated lock is not held by any thread

No `Possible data race` or lock-order violation was printed in that supplied log.
The run had selected the Helgrind fallback; its preceding TSan initialization
diagnostic was not included in the pasted output.

The original coordinator updated its completion predicate under the gate mutex,
then notified after unlocking. That pattern is permitted. The
[Helgrind manual](https://valgrind.org/docs/manual/hg-manual.html) describes this
as a dubious-notification check rather than necessarily a programming error.
The strict zero-diagnostic wrapper nevertheless stopped this run.

Revision 2 moves completion and launch-abort `notify_all()` calls inside the
same gate-mutex scope that updates their predicates. All coordinator notifications
now occur with that mutex held. Joins remain outside the gate lock. Table
operations, locks/stripes, traces, workloads and the 825-trial design are unchanged.
The batch timer still includes coordinator notification/release costs, so this
is recorded as a source revision and not silently relabeled as pilot version 1.

The original race checks remain active: no Helgrind suppression, warning filtering
or success override was introduced. The launcher must run the actual checks
again. A real race or unexplained failure still stops collection.

Original pilot ZIP and manifest bytes remain unchanged. Its source snapshot is
also copied into `legacy/pilot/`. `COORDINATOR_REVISION.json` records the old/new
runtime hashes. The supplied pre-fix diagnostic is retained under
`data/raw/diagnostics/` with its hash. The helper
`python3 scripts/validate_pilot_archive.py` audits the original pilot against its
own archived source version; it does not require revision-2 bytes to match the
historical version-1 hash. Main data must be collected fresh with revision 2.

## Run

Extract this fixed package into `~/track-a`, then:

```bash
cd ~/track-a/A4_CONCURRENCY
bash scripts/run_main_a4.sh
```

The failed attempt did not start the main experiment, so no completed 825-trial
study is being discarded. Keep the laptop plugged in with Performance selected.

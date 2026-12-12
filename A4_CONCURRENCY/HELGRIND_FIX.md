# Coordinator revision 3 — POSIX semaphore gate

The latest laptop output confirms that revision 2 passed the standard Helgrind
checks. Its extended tests then stopped on three notification reports whose
stacks point into glibc's `__pthread_cond_wait_common`. These were not additional
application calls to notify without the gate mutex: revision 2 already moved
those calls under the mutex. The supplied latest attempt printed no data-race
report and did not start the main experiment.

Revision 3 removes the application condition-variable launch/completion path.
It uses direct POSIX counting semaphores:

1. Each worker pins itself, posts one ready token and waits for a start token.
2. The coordinator consumes all ready tokens, starts timing and posts T starts.
3. Each worker completes its operation loop and posts one done token.
4. The coordinator consumes T done tokens, ends timing and joins every worker.

A creation failure marks cancellation, posts enough start tokens for existing
workers, and joins them before destroying synchronization objects. Worker/setup
errors complete the handshake and are reported after joins. Interrupted
semaphore waits retry. The timer still excludes construction, pinning, ready
wait and joins, while including release/completion synchronization. An empty-gate
measurement remains available without subtraction.

The [Helgrind manual](https://valgrind.org/docs/manual/hg-manual.html) recommends
using supported POSIX primitives directly and documents its semaphore
happens-before model. No custom spin gate, warning suppression, ignored error
summary or success override was added. The original strict TSan/Helgrind checks
still run and stop collection on failure.

Hash-table mutexes/stripes, the bucket/operation code, traces and 825-trial design
are unchanged. The coordinator cost can change, so the main session explicitly
records revision 3 and its source hashes. Original pilot and failed attempts
remain separate; their data must not be pooled into main results.

Original pilot code is under `legacy/pilot/` and inside its unchanged ZIP.
Revision-2 runtime/notes are under `legacy/revision2/`. The original failure and
latest diagnostic output remain under `data/raw/diagnostics/` with hashes.
`COORDINATOR_REVISION.json` records all three runtime hashes. The original pilot
can still be audited with `python3 scripts/validate_pilot_archive.py`.

## Run

Extract the revision-3 package into `~/track-a`, then:

```bash
cd ~/track-a/A4_CONCURRENCY
bash scripts/run_main_a4.sh
```

The launcher first prints `A4 coordinator revision 3: POSIX semaphores`. It must
pass the laptop's actual checks before starting main calibration. No completed
main measurement is being discarded: both previous attempts stopped in tests.

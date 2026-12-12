# A4 main study specification and collection workflow

**Final status:** the December 11 laptop study is complete: 165 conditions, 825 trials, fresh audit PASS. Read [REPORT.md](REPORT.md) for the final results and [README.md](README.md) for analysis regeneration. The text below preserves the pre-collection plan and historical instructions; statements about pending work describe that earlier stage.


My first laptop pilot passed **96 trials**, 181 raw file hashes, the original
reference/stress checks and ThreadSanitizer. Windows Performance was recorded
before and after. The PMU capability probe returned errno 2 for all three events;
no hardware cycle/cache values are claimed. The pilot review is in
[PILOT_REVIEW.md](PILOT_REVIEW.md).

This package prepares the full study; it is not the final report or submission.
The table and benchmark operation code remain unchanged. Coordinator revision 3
uses POSIX ready/start/done semaphores for Helgrind compatibility; see
[HELGRIND_FIX.md](HELGRIND_FIX.md). The original pilot source is preserved under
`legacy/pilot/` and inside its original ZIP. Additional files add main design,
up-to-16-worker tests and main collection/validation.

## Run in WSL

Extract the ZIP into `~/track-a`, preserving existing `A4_CONCURRENCY/data/raw/`
results. Keep the laptop plugged in, select Windows Performance mode and close
unnecessary heavy applications. Run:

```bash
cd ~/track-a/A4_CONCURRENCY
bash scripts/run_main_a4.sh
```

No new Python packages, sudo, `perf` installation or Windows administrator step
is required. The launcher rebuilds and runs the original tests, the additional
main tests, and then collection. It stops on a detected race or unexplained
correctness/tool failure. Known sanitizer runtime initialization failure remains
explicitly unavailable, with Helgrind fallback if already installed.

Allow approximately **10–25 minutes**, with longer runs possible under host
load. First it calibrates each condition, then prints an estimate using observed
process/reset/validation costs and the selected timed work. Some large-table
construction/verification phases may take longer between progress lines. Progress
prints every five conditions during the five repeats. The estimate is based on
the first seed and cannot guarantee identical later contention or host activity.

The output is a new `data/raw/a4-main-SESSION/` directory and adjacent ZIP:

```bash
explorer.exe "$(wslpath -w "$HOME/track-a/A4_CONCURRENCY/data/raw")"
```

Upload that newly printed **a4-main ZIP** for review. Original pilot data remain
separate. A failed collection is also archived with its diagnostic.

## Design: 165 conditions × five repeats = 825 trials

On the recorded 20-CPU guest:

| Family | Conditions | Scope |
|---|---:|---|
| Uniform table workloads | 120 | 3 key universes × 5 worker counts × 2 locking strategies × 4 workloads |
| Hot mixed access | 30 | 3 universes × 5 worker counts × 2 strategies; 90% accesses to 64 logical keys |
| Atomic counter layout | 15 | 5 worker counts × packed/padded/shared layouts |

The universes are **10,000 / 100,000 / 1,000,000** keys, and worker counts are
**1 / 2 / 4 / 8 / 16** where allowed. Smaller CPU masks reduce coverage explicitly,
without relabeling unavailable counts as completed. Each worker is pinned to one
of the first T allowed guest CPUs. These IDs do not establish physical P/E/SMT
identity. Guest CPU/cache metadata and power/quota records remain part of the data.

Table workloads are lookup-only, fresh insert-only, update-heavy (20% find / 40%
insert / 40% erase) and mixed (70% find / 15% insert / 15% erase). N is a key
universe/fresh-insert-batch size: lookup starts with N resident entries, insert
with none, and mixed/update with N/2. Do not label all workloads as starting with
N stored entries. Each round makes N total attempts, partitioned among T workers.

Five table input/trace seeds are fixed in `scripts/design_main_a4.py` before main
collection. A repeat uses the same seed across locking strategies/conditions.
These are five input populations, not five reuses of the pilot's fixed seed.
Atomic counters have no randomized key input and use five timing repeats. Pilot
and calibration timings are excluded from main medians.

## Timing, validation and controls

The original driver remains unchanged. It times fresh rounds, excluding reset,
prefill, thread creation, ready waits, joins and correctness checks, while
including release/completion coordination and the actual operation loop. Inner
bucket allocation is part of insertion. Trace/result traversal and local
statistics are also included. A separate empty-gate control is retained without
subtraction. Calibration targets 0.15 s of summed batch time, capped at 256 table
rounds or 50 million increments/worker. Exact selected counts are recorded.

A separate fresh-table pass samples instrumented latency across each worker's
trace; it does not contribute to bulk throughput. Raw samples and clock/wrapper
baselines are retained. Quantiles are never subtracted or labeled pure cache
latency. Operation successes and mixed final states can differ with schedules;
report attempted throughput and actual successful update counts separately.

The main launcher adds:

- Native, ASan/UBSan and attempted TSan stress with up to **16 guest workers**,
  using the same frozen table implementation. Shared-key per-key balances,
  private-key sequential references and contended duplicate operations are checked.
- **70 main-seed Python sequential/trace oracles** and **20 additional bounded
  histories** on the normal CPU set, alongside the original 56/32 checks.
- Test/binary/source hashes tied to the actual collection. A race-detector build
  is never sufficient to claim a runtime pass. Leak checks remain disabled.

The main auditor verifies raw byte hashes, exact condition/repeat coverage, the
seed/placement/amount policy, native/sanitizer records, legal archived histories,
operation-count/rate identities and raw latency quantiles. Every distinct table
trace is paired across locking strategies and checked for consistent fingerprints.
For efficient independent reconstruction, Python rebuilds every smallest-size
seed/thread/workload trace, plus every larger first-seed single-worker mode.
Other large traces rely on paired fingerprints, the unchanged source and the
main-seed oracle evidence; they are not claimed as independently reconstructed
full large traces.

```bash
python3 scripts/validate_main_a4.py data/raw/a4-main-YOUR-SESSION
```

This creates a fresh processed directory. Do not overwrite the original ZIPs or
replace manifest hashes to accept modified data. Main analysis/plots/report and
rubric mapping follow review of the laptop results.

## Interpretive limits to retain

The pilot's eight-worker padding ratio was about 14.5×, and stripe gains flattened
with more workers. Those are hypotheses to retest, not guaranteed main results.
Hot keys also change locality/hit/success behavior, so a hot-versus-uniform
comparison does not isolate only lock contention. The shared-counter control
has true contention; it does not become independent work through padding.

Use fixed-total-work speedup within a strategy and dataset for Amdahl reasoning.
Growing lock/allocator/coordination cost and heterogeneous guest execution can
invalidate a simple fitted serial fraction. Do not clip anomalous or sub-one
speedups into a misleading physical interpretation. Use OS context switches and
CPU time as such; the PMU probe is capability evidence, not a table or coherence
measurement. If actual event support changes, scoped counter collection is a
separate follow-up, rather than fabricated values in the existing table data.

`--smoke` is a small software-check design, labeled separately and excluded from
performance reporting. It cannot substitute for the 825-trial main study.

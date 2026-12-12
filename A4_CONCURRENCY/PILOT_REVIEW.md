# A4 laptop pilot review

Original archive: `data/raw/a4-pilot-20261208-175109-443784.zip`.
All **48 conditions / 96 trials / 181 raw file hashes** passed fresh validation,
including source/test provenance, full independently generated trace fingerprints,
counts, worker placement and raw latency quantiles. The native, ASan/UBSan and
ThreadSanitizer suites passed. The archived concurrent histories had legal
sequential explanations. Leak checking was disabled explicitly and is not claimed.

Windows Performance was recorded at both ends; the snapshots span approximately
**17:51:10–17:52:16 EST, December 8, 2026**. The process/root cgroups had no finite
CPU quota. The guest reported 64-byte cache lines. Worker pinning is verified
at the guest level, without a physical P/E/SMT placement claim.

## Locking comparison, N = 100,000

Two-repeat median throughput in million attempted operations/second:

| Workload | Global mutex, 1 worker | Global mutex, 8 workers | Striped, 1 worker | Striped, 8 workers |
|---|---:|---:|---:|---:|
| Lookup | 25.49 | 6.76 | 27.19 | 53.47 |
| Fresh insertion | 16.88 | 3.22 | 17.39 | 22.84 |
| Update-heavy | 21.18 | 4.73 | 20.87 | 35.90 |
| Mixed 70/30 | 23.11 | 5.43 | 24.14 | 46.35 |

Coarse locking regressed from its one-worker baseline as contention increased.
Stripes improved multiworker throughput, but uniform lookup rose only from
**52.85** at four workers to **53.47** at eight. Fresh insertion scaled less than
lookup; allocation and exclusive bucket operations remain in the measured API.
OS statistics and raw samples are available, but no measured cache/coherence
counter cause is inferred from these rates.

For striped hot mixed access, throughput rose from **34.82** at one worker to
**42.84** at eight, versus uniform mixed's **24.14 → 46.35**. This suggests a
locality/contention tradeoff worth retaining in the main sweep. Hot traces also
change hit/success behavior, so this is not an isolated lock-only experiment.

## False sharing and counter capability

At eight workers, median aggregate atomic-increment throughput was:

| Counter layout | Million increments/second |
|---|---:|
| Packed independent 8-byte slots | 76.81 |
| Padded independent 64-byte slots | 1,110.83 |
| One truly shared counter | 71.60 |

The padded/packed ratio was about **14.46×**. Address offsets/alignment and exact
counter totals passed checks. One-worker packed/padded rates were **210.96 /
216.08** M/s. Keep that control and all repeats; the pilot alone is not a physical
cache-coherence event measurement or proof of native core placement.

The PMU probe returned errno **2** for cycles, instructions and generic cache
misses. All were unavailable in this session; the zeroed failed-probe arrays are
not measured zero event rates. No LLC/coherence counter values are asserted.
The next stage will retain this limitation and probe again without changing
permissions or fabricating a cycle estimate.

This fixed-seed, two-repeat pilot is preliminary. Main collection adds the
10k/100k/1M universes, up to 16 workers, five predefined table seeds and five
counter timing repeats. Original pilot performance stays separate from main
summaries. Raw tail samples remain instrumented and are never baseline-subtracted.

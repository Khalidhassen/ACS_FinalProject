# A3 main study — next collection

**Completion note:** The main study was completed on my laptop on December 7, 2026. All 670 trials passed fresh validation. The pre-collection plan below is retained for design provenance; final results are in REPORT.md and reproduction commands in README.md.

The first laptop pilot passed all 66 trials and its data/source/placement checks.
It exposed a Bloom accuracy miss and high-load Cuckoo failures; both are retained.
This package prepares the main experiment, not the final report.

## Run in WSL

Extract this ZIP into `~/track-a`, preserving existing `A3_FILTERS/data/raw/`
results. Keep the laptop plugged in with Windows Performance mode selected and
close unnecessary heavy applications. Then run:

```bash
cd ~/track-a/A3_FILTERS
bash scripts/run_main_a3.sh
```

The launcher rebuilds the unchanged C++ code, runs the original correctness and
address/undefined-behavior sanitizer checks, runs 24 additional Python-reference
cases for the main sizing/seed choices, then starts collection. No sudo or
additional Python packages are required. Leak checking remains disabled and
is not claimed as sanitizer coverage.

Allow approximately **10–25 minutes**, with more time possible under other loads.
The collector first calibrates all 134 conditions. Large construction and
verification phases may take longer between progress lines. After calibration
it prints an estimate based on measured process overhead plus timed lookup work.
Collection progress prints every five conditions. The estimate can change with
hash seeds, failed-insertion pressure, frequency and host activity.

The normal run requires at least 2 GiB guest memory available before collection;
the recorded 7.6 GiB WSL environment has sufficient room when other applications
are not consuming it. The largest tested XOR construction uses a substantial
temporary buffer, which is recorded separately from its query-time footprint.

The result is a new `data/raw/a3-main-SESSION/` directory and adjacent ZIP.
Upload that newly printed ZIP for review. Failures are preserved and labeled,
not silently replaced with successes.

```bash
explorer.exe "$(wslpath -w "$HOME/track-a/A3_FILTERS/data/raw")"
```

## Study design: 134 conditions × five seeds = 670 trials

| Family | Conditions carrying label | Scope |
|---|---:|---|
| Accuracy / mix / size profiles | 81 | 3 filters × 1M/5M/10M keys × 5%/1%/0.1% accuracy goals × 0%/50%/90% negative share |
| Packed fingerprint widths | 18 | XOR/Cuckoo × 1M/5M/10M keys × 8/12/16 bits, 90% negatives |
| Dynamic occupancy | 36 | Cuckoo × 2 capacities × 3 fingerprint widths × 6 requested loads |
| Bloom sizing diagnostic | 2 | Original and intermediate sizing inputs at 1M keys, retaining the missed-goal configuration |

Counts overlap: three Cuckoo 8-bit cases are shared controls between profiles
and fingerprint studies. The unique count is 134, not the sum of family counts.

Dynamic capacities are 1,048,576 and 8,388,608 slots, with requested initial loads
50%, 75%, 90%, 95%, 97%, 98.5%. The actual accepted key count and achieved load
can be lower if insertion rejects keys. These are fixed-capacity occupancy
studies, separate from the exact attempted 1M/5M/10M lookup-size profiles.

Main conditions use 200,000 timing queries and 10,000 raw per-query latency
samples plus 10,000 timer/wrapper-baseline samples. Accuracy uses 2M guaranteed
nonmembers, or 5M where fingerprint width is at least twelve bits. The larger
negative sample gives rare false positives a more useful observation count;
zero observed events still has a positive uncertainty bound.

The exact five seeds are fixed in `scripts/design_main_a3.py` before collection.
They vary input/hash seeds, and each repeat uses the same seed consistently
across conditions. This changes filter populations instead of timing the exact
same filter five times. Sizes within a seed use nested key sets. Report the
five-population spread separately from each trial's approximate binomial FPR
interval; do not pool them and imply that the interval captures all variability.

The single-thread API remains deliberate. Thread scaling is conditional in the
handout on implementing concurrency. Physical P/E/SMT placement, host clocks,
temperature and cache-miss rates are not inferred from guest CPU pinning.

## Bloom goal versus constructor input

The pilot's constructor input of 0.001 produced about 0.00176 observed FPR:
**0.176%, missing a 0.1% goal**. This is a measured miss of an approximate sizing
rule, not a false-negative bug or a reason to overwrite raw results.

For the main 0.1%-goal Bloom profile, the same constructor receives a tighter
sizing input **0.00001**, increasing the bit allocation. The main diagnostics
also retain inputs **0.001** and **0.0001** at 1M keys. The goal is a separate
metadata field from the constructor's sizing input. An input of 0.00001 is
**not a claim of 0.001% achieved FPR**. Actual FPR decides the comparison, and
any remaining misses are retained as findings. The five seeds and main negative
samples were not used to select a winning measurement.

XOR and Cuckoo profile widths are selected from the requested goal, with their
usual discrete rounding. The target argument does not change their table once
explicit width and capacity are fixed. Duplicate computational controls are
shared rather than counted twice. Use measured FPR on space/accuracy axes.

## Timing and failure interpretation

The unchanged driver times allocation/initial fill, bulk lookup, instrumented
query latency and dynamic insertion/deletion phases separately. Repetitions
calibrate toward 0.12 seconds of bulk lookup and stay fixed for a condition
across its five seeds. Comparisons use query rates, not unequal total durations.
The lookup pool is reused after warm-up; this is not a cold-cache study.

Dynamic insertion attempts raise load, then known-present deletions lower it.
The batch has up to 1% of capacity, capped at 20,000 operations. The intervals
therefore differ by capacity. Report actual start/end loads beside throughput,
and distinguish **attempted insertions/s** from **successful insertions/s**.
The latter can be much smaller near saturation. Failed insertions roll back
and cannot remove an already accepted key. All accepted remaining keys are
checked after updates. Deleted keys may remain approximate positives.

Raw p95/p99 include timestamps and a noinline wrapper. The timer/wrapper
baseline remains visible, without percentile subtraction or negative values.
Build cost, XOR construction scratch, allocated object/buffer bytes, power-of-two
Cuckoo rounding and external key/query buffers remain separate quantities.

## Validate and finish

For the actual new results directory:

```bash
python3 scripts/validate_main_a3.py data/raw/a3-main-YOUR-SESSION
```

The auditor checks original byte hashes, source snapshots, exact study coverage,
seed/repetition policy, disjoint-query provenance, counts, raw percentile
identities, geometry/packing sizes, relocation bounds, update load intervals,
known-member checks and placements. It writes derived CSV/JSON into a fresh
processed directory and refuses to overwrite an existing one.

Plots, final analysis/report, lecture connections and rubric mapping follow
review of the main measurements. The intended figures cover space/accuracy,
negative-query lookup rates and tails, size/fingerprint effects, build costs,
and dynamic update/failure/eviction behavior.

`--smoke` is a short software check, explicitly labeled and excluded from the
main report. Its output cannot substitute for the full main experiment.

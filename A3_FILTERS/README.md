# A3 — Approximate membership filters

**Khalid Hassen · ECSE 4320/6320, Track A · December 7, 2026**

I compared a blocked Bloom filter, a static XOR filter and a dynamic Cuckoo
filter on my ASUS laptop. The completed main study contains **134 conditions ×
five predefined seeds = 670 trials**, plus a separate 66-trial pilot. A fresh
analysis validated the main archive's **837 raw file hashes**, source snapshots,
coverage, correctness records and numerical identities. Calibration timings and
pilot timings are excluded from main performance summaries.

Read [REPORT.md](REPORT.md) for the results, [RUBRIC-COVERAGE.md](RUBRIC-COVERAGE.md)
for the assignment evidence, and [AI-USE.md](AI-USE.md) for the division of work.
I carried out the laptop setup, compilation, execution and data collection and
provided the original archives. AI wrote the implementations, automated tests,
analysis/plotting scripts and report draft. I do not claim authorship of those
generated tests or undocumented independent manual validation.

## Main findings

- At 1M keys, 1% accuracy goal and 90% negative queries, XOR used **9.10 BPE** and
  reached **70.78 Mqueries/s**, versus Bloom's **12.46 BPE / 43.11 Mqueries/s**.
  Their achieved FPRs differ: **0.7851% versus 0.5192%**.
- XOR paid more construction work: **0.113 s versus Bloom's 0.0136 s** in that
  slice. Larger sets narrow its lookup advantage; static construction needs reuse.
- The original Bloom sizing diagnostic missed a 0.1% goal: **0.16345% measured
  FPR** at 1M keys. The larger main allocation measured **0.06115%**. Both the
  failure and the extra space cost are retained.
- Cuckoo updates slowed near saturation. At 98.5% requested initial load, the
  smaller 12-bit table achieved about **97.91%**, and its subsequent pressure
  batch rejected a median **79.79%** of new insertions. Accepted keys remained
  correct through insertion failures and known-present deletions.
- Raw lookup p95/p99 include timestamp/wrapper overhead. Baselines and samples
  are preserved; percentiles are never baseline-subtracted.

These are implementation- and environment-specific measurements. A PASS means
accepted-set correctness, not success of every insertion or every accuracy goal.

## Recorded environment

| Item | Recorded setup |
|---|---|
| Machine | ASUS-TUF, Intel Core i7-12700H |
| Execution | Ubuntu 22.04.3 under WSL2 on Windows; kernel 6.18.58.1-microsoft-standard-WSL2 |
| Guest resources | 20 exposed CPUs; approximately 7.6 GiB RAM; 24 MiB reported LLC |
| Tools | G++ 11.4.0, Python 3.10.12 |
| Main flags | C++17, `-O3 -march=native -Wall -Wextra -Wpedantic` |
| Placement | One thread, guest CPU 0, actual affinity verified in every trial |
| Power | Plugged in; Performance recorded before/after; no finite recorded guest CPU quota |
| Limits | Physical P/E/SMT placement, host frequency and temperature not verified or controlled; no cache/branch counters |
| Main collection | December 7, 2026, approximately 18:18–18:33 EST |

## Regenerate tables and plots from the submitted data

Work in the Linux home filesystem. Extract the submission so its `A3_FILTERS`
folder is under `~/track-a`, then:

```bash
cd ~/track-a/A3_FILTERS
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/analyze_a3.py
```

If `venv` is unavailable on Ubuntu, install its package once:

```bash
sudo apt update
sudo apt install python3-venv
```

The analysis verifies original archive SHA-256 values, safely extracts temporary
copies, runs the main and pilot validators, and regenerates derived CSV/JSON and
all eight PNG/SVG figures. It checks the recorded power snapshots too. It does
not need benchmark executables, hardware counters or a new performance run.
No raw archive, source snapshot or original manifest is rewritten.

Only Matplotlib is directly imported for plotting; its dependencies are resolved
by pip. Benchmark collection and validation use the Python standard library.
The analysis-tool versions and code hashes are recorded separately from the
original laptop environment in `analysis_provenance.json`.

## Rebuild and collect a new study

The collection requires Linux G++, Python 3 and `taskset`. On Ubuntu, install
missing build tools once if necessary:

```bash
sudo apt update
sudo apt install build-essential util-linux
```

Then, with AC power and Windows Performance mode selected:

```bash
cd ~/track-a/A3_FILTERS
bash scripts/run_main_a3.sh
```

The launcher rebuilds native executables, runs original and extended Python
checks plus native/sanitized tests, then collects a new timestamped session.
The study uses 1M/5M/10M-key lookup sets, five declared seeds, accuracy goals
5%/1%/0.1%, negative shares 0%/50%/90%, widths 8/12/16, and two fixed Cuckoo
capacities at six initial-load settings. It needs at least 2 GiB available guest
RAM. Allow roughly **10–25 minutes**, with longer runs possible. Calibration
prints an estimate based on the current machine.

The new directory and adjacent ZIP are under `data/raw/`. Original submitted
archives remain separate. Analyze a newly collected main archive explicitly:

```bash
python scripts/analyze_a3.py \
  --archive data/raw/a3-main-YOUR-SESSION.zip --allow-new-session
```

This does not add the new archive to the original hash record. Preserve its
session name and source history. To run only the correctness suite:

```bash
bash scripts/build_a3.sh
python3 scripts/selftest_main_a3.py
```

For a short software check, use `bash scripts/run_main_a3.sh --smoke`. Smoke
results cannot substitute for the full main study. The historical pilot launcher
is `bash scripts/run_pilot_a3.sh`.

## Repository contents

| Path | Contents |
|---|---|
| `src/filters.hpp` | Blocked Bloom, packed XOR and Cuckoo implementations |
| `src/a3_bench.cpp` | Build/query/update driver, disjoint key domains and raw latency samples |
| `src/a3_unit.cpp` | Packed boundaries, XOR/API checks, randomized Cuckoo invariants and rollback tests |
| `scripts/` | Build, pilot/main collection, Python table oracles, validators and `analyze_a3.py` |
| `data/raw/` | Two original ZIPs and `archive_sha256.json`; each ZIP includes per-process raw data, hypotheses, environment, source snapshots and its original manifest |
| `data/processed/` | Separate pilot/main CSV/JSON, audit evidence, dynamic table, findings and qualified build-amortization model |
| `plots/` | Eight figures, each in PNG and SVG |
| `REPORT.md` | Methods, quantitative results, lecture-topic connections, negative cases and limitations |
| `RUBRIC-COVERAGE.md` | Evidence mapped to the A3 handout's category weights |
| `AI-USE.md` | Honest division of work and validation provenance |
| `requirements.txt` | Plotting dependency |
| `DESIGN.md`, `MAIN_STUDY.md`, `PILOT_REVIEW.md` | Historical plans and pilot findings, retained with completion notes |
| `PREPARATION_CHECKS.md`, `PREPARATION_MAIN_CHECKS.md` | Assistant-machine software checks, separate from laptop results |

`bin/`, `.venv/` and Python cache files are generated locally. They are excluded
from the submission and Git. `.gitattributes` protects raw paths/ZIPs from line
ending normalization. Keep both raw ZIPs byte-identical; do not replace their
original manifest hashes to accept modified files.

## Figure guide and interpretation

| Figure | Question |
|---|---|
| `space_accuracy` | How many allocated bits/key buy the measured FPR? |
| `lookup_mix` | How does the negative-query share change bulk throughput at each size/goal? |
| `lookup_tails` | How do instrumented p95/p99 vary at the 1% goal, with baseline context? |
| `size_build` | What happens to throughput, construction cost, table size and XOR scratch as sets grow? |
| `fingerprints` | What accuracy and throughput change with packed 8/12/16-bit entries? |
| `dynamic_updates` | How do attempted/successful insertion and known-present deletion rates vary with requested load? |
| `dynamic_failures` | How do rejections, evictions and achieved occupancy explain the high-load breakdown? |
| `bloom_sizing` | What did the original sizing rule miss, and what did additional allocation cost? |

Full trial tables include all goals' p50/p95/p99, FPR counts and per-trial Wilson
bounds. The figures use medians across five seeds and labeled min–max ranges.
No thread scaling is claimed: concurrency was not implemented, and the A3
handout makes that experiment conditional. Architectural explanations are
qualified where counters or causal isolation are absent.

# A3 rubric evidence

This maps the completed files to the supplied ECSE 4320/6320 Track A handout,
A3, page 4. Category weights are the rubric's points, not a predicted grade.

| Category | Points | Submitted evidence | Limits to assess |
|---|---:|---|---|
| Implementation | 60 | `filters.hpp`: blocked Bloom plus XOR and dynamic Cuckoo; real packed widths; bounded peel/reseed and evictions; journal rollback; exact-ledger deletion; `a3_unit.cpp`; Python oracles; native/ASan/UBSan records in original archives; accepted-key checks in every trial | Single-thread API; project implementations, not optimized library replicas; LeakSanitizer disabled |
| Experiment design | 35 | `design_main_a3.py`; 134 unique conditions × five predeclared seeds; 1M/5M/10M sets; 5%/1%/0.1% goals; 0%/50%/90% negatives; 8/12/16-bit widths; two dynamic capacities and six requested loads; independent guaranteed-nonmember accuracy sets; original predictions/environment/power/placement records | Achieved FPR differs across profiles; Cuckoo lookup capacities round; WSL physical placement, host frequency/temperature not controlled |
| Performance results | 40 | Eight PNG/SVG figures; `trials.csv`, `summary.csv`, `dynamic.csv`; lookup rates and raw p95/p99; insert attempts/successes, failures, deletion rates, initial/pressure relocation histograms and actual occupancy intervals; min–max seed spread and per-trial FPR intervals | Instrumented tails include clock overhead; short update batches and temporal locality affect update rates; thread scaling conditional and not implemented |
| Analysis and insight | 30 | `REPORT.md`: BPE/FPR, static versus dynamic tradeoffs, actual-load rounding, size/width effects, construction scratch/amortization, negative-mix behavior, high-load rejection, branch/locality hypotheses, lecture-topic connections | No cache/branch counter evidence; no causal isolation of packing/branch effects; build-amortization numbers are a warm additive model |
| Reproducibility and AI-use | 15 | Build/run/oracle/validator/analysis scripts; `requirements.txt`; two byte-preserved raw ZIPs with hashes/source snapshots; fresh audit; processed data; `.gitattributes`; `README.md`; `AI-USE.md`; preserved failure/pitfall examples | Executables rebuilt rather than shipped; host platform cannot be fully reproduced from guest metadata |

## Required experiments and their files

| Handout item | Evidence |
|---|---|
| Blocked Bloom plus two advanced filters | `src/filters.hpp`, `src/a3_bench.cpp`, `src/a3_unit.cpp` |
| Space versus measured accuracy | `plots/space_accuracy.png`, `summary.csv`, FPR counts/intervals in `trials.csv` |
| Throughput and p95/p99 versus negative share | `plots/lookup_mix.png`, `plots/lookup_tails.png`; raw sample arrays in main ZIP; all goals in CSV |
| Dynamic updates versus load | `plots/dynamic_updates.png`, `plots/dynamic_failures.png`, `dynamic.csv` with start/end loads |
| Failures/evictions | Initial/pressure counts and relocation histograms in raw JSON and `trials.csv`; report saturation table |
| Width/size sensitivity | `plots/fingerprints.png`, `plots/size_build.png`; 8/12/16 bits and 1M/5M/10M lookup sets |
| Correctness pitfall/artifact | Unsafe absent-false-positive deletion witness; collision multiplicity and rollback; measured Bloom sizing miss; raw timestamp baseline and no percentile subtraction |
| Conditional thread scaling | Not applicable to this single-thread API; no concurrency or scaling claim |

## Common requirements

- **AI disclosure:** `AI-USE.md` distinguishes my actual laptop setup/execution/
  collection from AI-written implementation, checks, analysis and prose.
- **Predictions before results:** `predictions.txt` inside each original archive;
  historical design notes retain the pilot-informed main adaptation.
- **Controlled methodology:** compiler/flags, OS, guest CPU affinity, exposed SMT/
  cache information, repetitions, seeds, power snapshots and cgroup quota records.
  Uncontrolled host frequency, temperature and physical placement are explicit.
- **Correctness/sanity:** original self-test records; raw counts/checksums, exact
  accepted-key checks, Wilson bounds, raw percentile identities, and fresh audit.
- **Reproducible repository:** source, build/run/plot scripts, raw archives,
  processed CSV/JSON, figures, dependency file and README commands.
- **Negative/failure cases:** original Bloom sizing above its goal; Cuckoo
  saturation/rejections; nonmonotonic width performance; extra static build cost;
  timestamp overhead and deletion misuse demonstration.

Numerical results come from the five main seed populations. Pilot and calibration
performance are never pooled into the main medians. The fresh main validation
record is under `data/processed/a3-main-20261207-181836-204634/validation.json`.

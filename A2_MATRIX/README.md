# A2 — Dense versus sparse matrix multiplication

**Khalid Hassen · ECSE 4320/6320 · Track A**

I compared a blocked dense GEMM baseline with my own CSR sparse-A × dense-B
kernel, separating SIMD and threading and measuring density, size, layout,
tile, structure and conversion effects. I ran the experiments on my ASUS-TUF
laptop under WSL2. This folder contains the report, original data, complete
source, reproducible scripts, processed tables and figures.

Read [REPORT.md](REPORT.md) for findings, [AI-USE.md](AI-USE.md) for the division
of work, and [RUBRIC-COVERAGE.md](RUBRIC-COVERAGE.md) for the evidence mapping.

## Findings

- All **1,285 main matrix trials and 20 reference-probe trials** passed fresh
  validation, including original byte hashes and source provenance.
- The fixed row-major one-worker SIMD baseline has a sampled median cross-over
  between approximately **75% and 100% density** in all three density shapes.
  Some timing ranges overlap near the bracket; this is not an exact threshold.
- At 768-square/1%, SIMD alone gives **3.76×**, fourteen-worker scalar gives
  **5.88×**, and combined SIMD/threading gives **21.76×** over scalar one-worker.
- Short sparse work can lose with more workers. At rectangular 1% CSR, fourteen
  SIMD workers take **2.46×** as long as one SIMD worker.
- Conversion reverses some warm-kernel wins. The 64-square/50% case needs a
  modeled **five uses** to amortize conversion; a single use costs 2.63× dense.
- The smallest 1%-requested-density matrix contains **zero nonzeros** for this
  seed. Its timing is retained as an empty-A control and excluded from sparse
  FLOP/s and roofline plots.

![Density cross-over](plots/density_break_even.png)

## Environment

ASUS-TUF; Intel i7-12700H; native Windows reports 14 physical cores and 20 logical
processors. Collection ran in Ubuntu 22.04.3 under WSL2 kernel
6.18.58.1-microsoft-standard-WSL2, using G++ 11.4.0 and Python 3.10.12. The guest
exposes 20 CPUs; singleton OpenMP places bind up to fourteen guest workers.
**Guest IDs are not verified physical-core/P/E/SMT assignments.** Recorded Windows
power snapshots show Performance mode. Host frequency and temperature are not
fixed or measured. Full details and limitations are in the report.

## Reproduce the submitted analysis without rerunning benchmarks

Run from this folder in WSL/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/analyze_a2.py
```

The script verifies the original main ZIP SHA-256, safely extracts it to a
temporary directory, validates the original 1,606 raw file hashes, archived
sources, coverage, numerical identities and placement, then regenerates derived
CSV/JSON files and all eight PNG/SVG figures. It overwrites **derived** files
only and never rewrites the original ZIP or its manifest. Matplotlib is the
only direct plotting dependency; collection and correctness tests need only the
Python standard library plus GCC/OpenMP and binutils.

The submitted figures were generated with Python 3.12 and Matplotlib 3.10.8.
Analysis-tool versions are recorded separately from the laptop's collection
versions in `analysis_provenance.json`.

## Build and run correctness checks

```bash
bash scripts/build_main_a2.sh
python3 scripts/selftest_a2.py
python3 scripts/selftest_roofline.py
```

This runs 336 separate Python-reference matrix checks and 15 invalid-input
checks, plus 18 probe-reference checks and four invalid-input checks. AI wrote
the tests; I ran them on my laptop. `bin/` stores local builds, compiler flags,
disassembly and test records and is intentionally excluded from Git.

Both matrix paths disable automatic loop/SLP vectorization and FMA contraction.
Only the SIMD path uses explicit AVX2 intrinsics. Dense visits all k, including
zero A entries. OpenMP assigns whole output rows with static scheduling.

## Reproduce the main experiment on the documented laptop

Keep the laptop plugged in with Performance mode selected and minimize other
CPU-heavy work:

```bash
bash scripts/run_main_a2.sh
```

The launcher builds, runs both correctness suites and collects a new timestamped
session. The original main run took about 7.5 minutes; allow longer under other
loads. A calibration-based estimate is printed before the shuffled trials.
A new `data/raw/a2-main-SESSION/` directory and ZIP are produced. Failed sessions
are retained and labeled. No sudo is needed.

To analyze an additional, separately named main collection, keeping original
archive hashes intact:

```bash
python scripts/analyze_a2.py --archive data/raw/a2-main-NEW-SESSION.zip --allow-new-session
```

This mode is for the same fourteen-worker design. It does not permit a changed
ZIP with a preserved original filename to bypass its hash check. New source or
hardware conditions should be reported as separate studies. The pilot remains
reproducible with `python3 scripts/collect_a2.py --pilot`.

`MAIN_STUDY.md` records the collection design and commands; `ROOFLINE_MODEL.md`
documents useful-byte intensity, measured reference bandwidth, the empirical
compute reference and the qualified hardware peak estimate.

## Files and data provenance

| Path | Contents |
|---|---|
| `src/` | Driver, scalar/AVX2 dense and CSR kernels, bandwidth/compute probes |
| `scripts/` | Build, correctness, design, collection, validation and analysis scripts |
| `data/raw/a2-main-20261206-173651-313888.zip` | Original main-session bytes, source snapshots, self-test records and manifests |
| `data/raw/a2-pilot-20261206-171902-489202.zip` | Original pilot, kept separate from main results |
| `data/raw/archive_sha256.json` | SHA-256 of both original ZIPs |
| `data/processed/a2-main-20261206-173651-313888/` | All trials, medians/ranges, cross-overs, amortization, speedups, roofline data and validation |
| `data/processed/a2-pilot-20261206-171902-489202/` | Audited pilot summary and validation |
| `plots/` | Eight figures, each as PNG and SVG |

Plot names: `density_break_even`, `simd_threading`, `working_set`, `layout`,
`tiling`, `structure`, `conversion_amortization`, `roofline`.

Original raw data remain inside ZIP archives so Git line-ending normalization
cannot change their bytes. `.gitattributes` also marks raw paths and archives
as non-text. Do not regenerate or replace original manifest hashes to accept
altered raw data. New collections get new session names.

For GitHub, extract the submission ZIP and commit this **A2_MATRIX folder**
alongside the other project folders. Commit source, scripts, documents, the two
raw ZIPs, processed data and plots. Exclude `bin/`, `.venv/` and Python caches.

## Interpretation limits

Five repeats describe timing noise for a fixed random seed, not confidence
across independent matrix populations. Large numerical checks are sampled.
Cross-overs are implementation-specific; this is a simple dense baseline rather
than optimized BLAS. Structure cases have slightly different actual nnz. The
roofline uses useful logical bytes, not measured controller traffic; cached
small points can exceed a streaming-derived memory line. Optional GPU work is
not included.

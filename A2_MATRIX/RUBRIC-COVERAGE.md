# A2 rubric evidence

This maps the submitted files to the provided Track A A2 handout. The points
are the rubric's category weights, not a predicted grade or a claim that every
limitation earns full credit.

| Category | Rubric points | Evidence in this submission | Limits to assess |
|---|---:|---|---|
| Implementation correctness | 60 | `src/kernels.cpp`, `src/a2_bench.cpp`, `src/kernels.hpp`; own dense and CSR kernels; four scalar/SIMD/thread modes; row ownership; `selftest_a2.py`; original 336-test record; numerical checks in every timing process | Large timing cases use sampled references; simple blocked dense implementation |
| Experimental design | 35 | `design_a2.py`; 257 conditions, five repeats; densities 0.1%–100%, square/rectangular shapes, sizes 16–2,048, 1/2/4/8/14 workers, layouts, tiles and three sparsity structures; raw flags/power/topology metadata | Guest placement is not verified physical-core placement; fixed seed; host frequency/temperature not controlled |
| Break-even and roofline | 45 | `density_break_even` figure and `crossovers.csv`; `roofline` and `working_set` figures; `reference.csv`, `roofline.csv`; measured useful bandwidth and empirical compute probes; qualified peak estimate; conversion amortization CSV and figure | Median crossing bracket rather than exact threshold; overlapping ranges disclosed; useful-byte model is not measured DRAM traffic; conversion is an additive warm-kernel model |
| Reproducibility and AI-use | 20 | Build/run/validation/analysis scripts; `requirements.txt`; two original raw ZIPs plus SHA-256; processed tables; PNG/SVG plots; `.gitattributes`; `AI-USE.md`; original hypotheses; negative cases and benchmark pitfalls | Recorded binary hashes are preserved, but local executables are rebuilt rather than shipped |
| Report quality | 30 | `REPORT.md`, eight figures, equations, uncertainty/limitations, architectural connections and practical choice; `README.md` with commands | Course-slide-specific citations are not asserted without supplied lecture slides |
| Optional GPU | Bonus | CPU-only scope | Optional GPU extension not attempted |

## Required items, file by file

- Dense GEMM / CSR-SpMM: `src/kernels.cpp`; scalar and explicit eight-float AVX2,
  compiled into separate objects with automatic vectorization disabled.
- Correctness: `scripts/selftest_a2.py`, `scripts/selftest_roofline.py`, driver
  checks, original test records inside the main ZIP, fresh `validation.json`.
- Separated SIMD/threading: `plots/simd_threading.png` and `speedups.csv`.
- Density cross-over: `plots/density_break_even.png`, `density.csv`, `crossovers.csv`.
- Working sets: `plots/working_set.png`, `summary.csv`; empty-A small case marked.
- Layout/tiling/structure: the three corresponding figures and raw trial table.
- Roofline: `plots/roofline.png`, `roofline.csv`, `reference.csv`, `ROOFLINE_MODEL.md`.
- Conversion/reuse: `plots/conversion_amortization.png`, `amortization.csv`.
- Negative/failure case: fully dense CSR loss, sparse threading/layout/imbalance
  losses, conversion reversal, and the zero-nonzero small-matrix control.
- AI-resilience checkpoint: dense zero skipping and operation-count pitfalls
  corrected; observed empty-A case and cached-roofline interpretation documented.

The exact numeric inputs to plots are under
`data/processed/a2-main-20261206-173651-313888/`. Medians and min/max ranges use
only the five main repeats, never pilot or calibration timings.

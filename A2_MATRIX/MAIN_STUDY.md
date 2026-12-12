# A2 main study — collection design

My first pilot passed review: all 88 trials, numerical checks, recorded worker
placements, source provenance and original byte hashes passed. The completed
main study used five shuffled repeats per condition. This document preserves
the collection design and rerun instructions; the findings are in `REPORT.md`.

## Run in WSL

Keep the laptop plugged in with Windows Performance mode selected, and close
unnecessary heavy applications. Extract this package into `~/track-a`, preserving
the existing `A2_MATRIX/data/raw/` results. The ZIP replaces the supplied source
and scripts; it does not delete existing results or include assistant-machine
benchmark measurements or binaries.

```bash
cd ~/track-a/A2_MATRIX
bash scripts/run_main_a2.sh
```

This command builds both executables, runs the 336 matrix reference tests and
15 invalid-input checks, runs 18 additional roofline-probe checks and four
invalid-input checks, then starts collection. A failed step stops the launcher.
No sudo, NumPy, Matplotlib or new system packages are needed for collection.

Allow approximately **10–20 minutes**, with variation from scheduling and heat.
Calibration prints progress every 25 conditions, then estimates the remaining
matrix runtime using measured per-process overhead as well as timed kernel work.
During collection it prints progress every 10 trials. A period without a progress
line during a large calibration is not itself a failure.

The output is a new `data/raw/a2-main-SESSION/` folder and adjacent ZIP. Upload
the printed ZIP for review. Failed sessions are also preserved and labeled;
do not treat them as completed runs.

```bash
explorer.exe "$(wslpath -w "$HOME/track-a/A2_MATRIX/data/raw")"
```

## Design

With all fourteen requested guest CPUs available, the design has **257 unique
matrix conditions × five repeats = 1,285 timed matrix trials**, plus 20 timed
roofline-probe trials. Shared controls are deduplicated across study families.
There is one calibration process per matrix condition, excluded from main results.

| Family | Conditions carrying this label | Variables |
|---|---:|---|
| Density | 60 | Three shapes; densities 0.1%, 0.5%, 1%, 2.5%, 5%, 10%, 25%, 50%, 75%, 100%; dense and CSR SIMD, one worker |
| Baselines | 36 | Scalar/SIMD, dense/CSR, three shapes and selected densities, one worker |
| Scaling | 80 | 1, 2, 4, 8, 14 workers; scalar and SIMD separately; square/rectangular; 1% and 50% density |
| Size/cache | 32 | Squares 16, 32, 64, 128, 256, 512, 1,024, 2,048; dense/CSR; one/fourteen workers; 1% density |
| Layout | 32 | Row/column B and C; dense/CSR; one/four workers; square/rectangular; 1% and 50% density |
| Tiling | 27 | Dense column tile 16/64/128 × k block 8/32/128; CSR output tile 8/32/64/128/256 where it fits |
| Structure | 48 | Uniform, banded and imbalanced rows; square/rectangular; 1%/10%; one/fourteen workers |
| Conversion | 6 | Small 64-square, 50%/75%/100%, dense/CSR; conversion also recorded in every other condition |

Family counts overlap and must not be added to obtain the unique-condition count.
Square density/scaling cases include 256 and 768; the main rectangular case is
A=1,024×768 and B=768×128. The 2,048-square dense logical footprint is 48 MiB,
above the reported 24 MiB L3. This does not guarantee an exact cache boundary:
other data, the access order, index storage and host activity matter too.

The matrix kernels are byte-identical to the successful pilot. The added code
defines the larger design, collects data and implements the roofline probes.
The original pilot ZIP and its audited CSV are included for provenance.

## Measurement controls

- The default collector selects the first fourteen allowed Linux guest CPUs.
  `--max-threads` and `--cpus` can deliberately reduce this, with the changed
  design recorded. Fourteen workers matches the physical core **count** of the
  documented i7-12700H; it does not prove fourteen distinct host cores or expose
  the actual P/E/SMT placement of WSL guest CPUs. Scaling is reported as guest
  worker scaling with this limitation.
- Five repetitions use the same input seed, so spread describes timing noise
  for fixed inputs, not a confidence interval across arbitrary sparse matrices.
- Every condition calibrates its repetition count to about 0.2 seconds, with a
  cap of 100,000 repetitions and a minimum of one. Large slow conditions can
  exceed the target. A condition's count is fixed across all five repeats.
- The timer includes output clearing and per-multiply OpenMP region/barrier
  overhead. Two warm-up multiplies precede each timed matrix process. This is
  intentional: repeated tiny sparse calls can lose to threading overhead.
- Scalar and explicit AVX2 versions retain the same compiler flags as the pilot;
  FMA contraction and automatic vectorization remain disabled in both versions.
- The audit checks numerical reference scope, trial coverage, output agreement,
  FLOP/timer identities, placements, source snapshots and original raw bytes.
  Keep raw data unchanged and preserve the ZIP to protect byte integrity.

## Roofline probes and interpretation

Read [ROOFLINE_MODEL.md](ROOFLINE_MODEL.md) for the model and its limitations.
The collector runs streaming bandwidth and register-compute probes with one
and up to fourteen workers, five repeats each. The streaming probe uses three
64 MiB arrays (192 MiB total), with ordinary temporal AVX2 stores. It reports
**12 useful bytes per element**: two four-byte reads and one four-byte write.
This is useful-byte bandwidth, not a physical memory-controller measurement.

The compute probe uses eight independent AVX2 registers, each updated with
separate multiply and add operations: 8 registers × 8 lanes × 2 operations =
128 FLOPs per iteration per worker. Its throughput is an empirical non-FMA
reference, not a guarantee that the matrix kernel can attain it. Small probes
are checked against a separate Python float32 recurrence and exact array sum;
large compute probes additionally check finite ranges.

## After collection

Use the actual output directory to validate and create derived CSV files:

```bash
python3 scripts/validate_main_a2.py data/raw/a2-main-YOUR-SESSION
```

This creates a new processed session directory. It stops if that directory
already exists. The submitted results have been validated and plotted. Figures cover density
cross-over, separated SIMD/threading speedups, working-set changes, layout,
tiling, structure, conversion amortization and roofline placement. For the
preserved ZIP in this final package, `python scripts/analyze_a2.py` safely
extracts and revalidates it before regenerating derived tables and figures.
Read `REPORT.md` for the completed interpretation.

For a short software check only, `bash scripts/run_main_a2.sh --smoke
--max-threads 4` runs small cases under the same collection/audit path. A smoke
session is explicitly labeled and cannot substitute for the main collection.

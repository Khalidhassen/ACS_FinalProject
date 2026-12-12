# A2 — Dense versus sparse matrix multiplication

**Khalid Hassen · ECSE 4320/6320 · December 6, 2026**

## Question and main findings

I compared my dense GEMM baseline with my own CSR sparse-A × dense-B kernel to
find when avoiding zero entries pays for sparse metadata, conversion and
parallel overhead. For the fixed row-major AVX2 baseline, CSR won the median
runtime comparison through the 75% density sample and lost at 100% in all three
tested shapes. This brackets the sampled cross-over; it does not locate an
exact universal threshold. Some five-run ranges overlap near that boundary.

Separating SIMD from threading changed the conclusion. For 768-square dense
multiplication at 1% density, SIMD alone gave **3.76×**, threading alone with
fourteen workers gave **5.88×**, and their combination gave **21.76×** relative
to scalar with one worker. Short sparse calls did not scale the same way.
For the rectangular 1%-density CSR case, fourteen SIMD workers took **2.46×
as long** as one SIMD worker.

These cross-overs describe the supplied simple blocked kernels. They are not a
comparison against optimized BLAS or a claim about every sparse matrix.

## Hypotheses and experiment design

My AI-assisted predictions were saved before each collection. The main-study
predictions were recorded **after reviewing the pilot**, rather than claimed as
independent predictions made before any measurements:

1. CSR should benefit at low density, while index traffic and output updates
   could erase its advantage near dense inputs.
2. Contiguous AVX2 updates should help, but gathers/reductions and short OpenMP
   regions could limit layout and threading gains.
3. Uneven nonzero counts should hurt static row scheduling; tile sizes and
   working sets should change locality and overhead.
4. Dense-to-CSR conversion could reverse a kernel-only win for low reuse.

I first collected 44 pilot conditions with two repeats. The main study used
**257 unique matrix conditions, five shuffled repeats each: 1,285 matrix
trials**, plus **20 bandwidth/compute-probe trials**. Calibration results and
pilot results are preserved separately and are excluded from main result tables.
The main collection ran from approximately 17:36:51 to 17:44:21 EST on December 6.

I swept requested density from 0.1% to 100%, square and rectangular dimensions,
one/two/four/eight/fourteen guest workers, row/column layouts, dense J/K blocks,
CSR output tiles, and uniform/banded/imbalanced sparsity. The size sweep covered
N=16 through 2,048. Shared controls belong to multiple experiment families but
are counted only once. `MAIN_STUDY.md` and the raw `design.json` give the exact
matrix. Throughout this report, a shape `(M,K,N)` means A is M×K and B is K×N;
the figures' N³ label is shorthand for a square GEMM's three dimensions.

## Environment and controls

| Item | Recorded configuration |
|---|---|
| Host | ASUS-TUF, Intel Core i7-12700H; Windows reports 14 physical cores and 20 logical processors |
| Execution | WSL2, Ubuntu 22.04.3 LTS, kernel 6.18.58.1-microsoft-standard-WSL2 |
| Compiler / collector | GCC/G++ 11.4.0; Python 3.10.12 |
| Flags | C++17, `-O3 -mavx2 -fno-tree-loop-vectorize -fno-tree-slp-vectorize -ffp-contract=off -fopenmp -Wall -Wextra -Wpedantic` |
| Placement | Singleton OpenMP places on the first 1/2/4/8/14 selected guest CPUs; static row scheduling; dynamic teams disabled |
| Power | Windows Performance plan in both recorded snapshots; laptop plugged in as my setup condition |
| Guest memory | 7.6 GiB exposed; approximately 6.8 GiB available before collection |
| Guest caches | L1d 480 KiB across 10 instances; L2 12.5 MiB across 10 instances; L3 24 MiB |
| Timing repeats | Five per condition, fixed seed 4320; two warm-up multiplies per timing process |

Windows' native core count differs from the guest's displayed ten-core,
two-thread topology. **A guest CPU ID does not establish a physical P-core,
E-core or SMT sibling assignment.** Fourteen workers matches the native core
count, but the results measure guest-worker scaling, not verified fourteen-core
physical pinning. No finite CPU quota was recorded in the process cgroup or its
root. Host scheduling, actual frequency and temperature were not fixed or
measured; the Performance plan is a policy setting, not a fixed-clock claim.
PMU/cache-miss counters were not collected.

Each condition calibrated a repetition count toward 0.2 seconds, then retained
that count for its five repeats. A slow multiply can exceed the target and fast
conditions can hit the 100,000-repetition cap. Comparisons use **time per
multiply**, not total time across unequal repetition counts. Timers include
output clearing and OpenMP region/barrier overhead. Generation, allocation,
conversion and reference checks are outside the kernel timer.

## Implementations and correctness

A remains dense row-major for the dense kernel. The row-owned dense algorithm
visits every k, including zero A entries, and tiles output columns and k.
CSR stores sorted unique column indices, nonzero float32 values and row offsets.
Its row-major kernel updates an output-column tile for each nonzero. Each worker
owns whole output rows; workers do not write the same output element.

The scalar path has automatic loop/SLP vectorization disabled. The SIMD path
uses explicit eight-float AVX2 multiply and add instructions with scalar tails.
FMA contraction remains disabled in both. Disassembly confirms scalar arithmetic
in the scalar object and packed arithmetic in the SIMD object. With column-major
B and C, dense SIMD uses contiguous-k reductions while CSR SIMD gathers B by
its stored column indices. Layout is generated before timing; layout-packing
costs are not charged or interpreted as an end-to-end benefit.

I ran **336 supplied Python-reference matrix tests and 15 invalid-input checks**,
covering signed inputs, zeros, full density, sparse empty rows, rectangular and
odd dimensions, SIMD tails, tile widths, both layouts and multiple workers.
The Python oracle reconstructs inputs from the seed, reconstructs dense A from
CSR and computes every small output separately. AI authored these separate
implementations; running them does not imply independent human authorship.

Each timing process also checks CSR invariants, every output for finiteness, and
a double reference. If MKN ≤ 2,000,000 it checks every output; otherwise it checks
2,048 deterministic sampled cells, which may repeat. Large checks are therefore
**sampled, not exhaustive**. All 1,285 matrix and 20 probe trials passed their
recorded checks. The new probe tests add 18 independent small-case checks and
four invalid-input checks. Fresh analysis verified all 1,606 main-session file
hashes, the original ZIP hash, archived source hashes, trial coverage, placements,
output agreement and timer/FLOP identities.

## Density break-even

![Density and runtime](plots/density_break_even.png)

The figure uses actual nonzero density, row-major AVX2, one worker and default
tile 64 / k block 32. Points are five-run medians; bars show the full min–max
range. Orange bands mark the adjacent sampled **median-crossing interval**.

| Shape (M,K,N) | 1% dense / CSR ms | 75% dense / CSR ms | 100% dense / CSR ms |
|---|---:|---:|---:|
| 256,256,256 | 1.592 / 0.0212 | 1.633 / 1.326 | 1.543 / 1.748 |
| 768,768,768 | 47.397 / 0.5158 | 45.308 / 43.106 | 46.276 / 61.166 |
| 1,024,768,128 | 9.798 / 0.1127 | 9.593 / 7.839 | 9.154 / 10.447 |

The actual lower ends of the three sampled crossing brackets are approximately
75.03%, 75.07% and 75.08%; their upper ends are 100%. At 768-square/75%, ranges
overlap: dense 42.94–45.97 ms versus CSR 41.90–44.78 ms. At the fully dense
rectangular endpoint, ranges also overlap. These ranges are descriptive timing
spread, not confidence intervals. I therefore report the median bracket with
that uncertainty, rather than interpolate an exact threshold.

At 1% density, the 768-square kernel time improves by 91.89×, largely because
CSR avoids almost all multiply/add work. That is not 91.89× higher executed
FLOP/s. Dense throughput counts 2MKN operations; CSR counts 2nnzN. The separately
labeled dense-equivalent throughput is never used as executed CSR FLOP/s.
These are conventional algorithm FLOP counts, not hardware-counter measurements;
extra horizontal-reduction operations are not added to that convention.
At 100% density, CSR carries metadata without skipping work and loses this
baseline comparison. Better dense packing/register blocking could shift the
cross-over, as could different tile sizes or required output layouts.

## SIMD and thread scaling

![Separated SIMD and threading](plots/simd_threading.png)

For 768-square dense multiplication at 1% density:

| Execution mode | Median ms | Speedup over scalar, one worker |
|---|---:|---:|
| Scalar, one worker | 178.395 | 1.00× |
| SIMD, one worker | 47.397 | 3.76× |
| Scalar, fourteen workers | 30.315 | 5.88× |
| SIMD, fourteen workers | 8.198 | 21.76× |

Speedups are ratios of medians. Figure bars divide the fixed scalar baseline
median by the condition's min/max runtime; they are not paired confidence
intervals. The SIMD-only horizontal reference makes its effect separate from
thread scaling.

At 1%-density 768-square CSR, SIMD runtime falls from 0.516 ms at one worker to
0.268 ms at four, then rises to 0.436 ms at fourteen. For the rectangular case,
one-worker SIMD takes 0.113 ms and fourteen workers take 0.277 ms. The repeated
team/barrier costs matter when zero-skipping leaves little work. The smallest
fourteen-worker calls take roughly 0.25–0.27 ms, consistent with a substantial
parallel overhead floor, although this experiment does not isolate that cost
from host scheduling. At 50% density there is enough work for fourteen-worker
CSR SIMD to improve substantially.

These trends connect to thread-level parallelism and Amdahl-style overhead
reasoning. SIMD reduces per-call compute work and can expose costs that
multithreading cannot hide. I do not fit a universal serial fraction: hybrid
placement, frequency, load balance and cache behavior also change with workers.

## Layout, tiles and sparsity structure

![Layout comparison](plots/layout.png)

Column layout helps the tested dense reduction path but hurts CSR. For the
one-worker rectangular 1% case, dense drops from 9.798 to 7.205 ms, while CSR
rises from 0.113 to 0.740 ms. Dense gets contiguous k loads; CSR needs indexed
gathers and reductions. This is an architectural explanation supported by the
implemented access patterns, not a counter-based attribution. B and C change
layout together, so the result is not an isolated B-layout experiment.

![Tile sizes](plots/tiling.png)

At 768-square/10%, the best sampled dense tile/block pair is J=128, K=32,
44.00 ms, compared with 46.95 ms at the default 64/32. CSR improves from
5.322 ms at tile 64 to 4.464 ms at tile 256. Tile 8 takes 13.50 ms: repeatedly
traversing CSR metadata for narrow output tiles adds work. The rectangular
case favors dense 128/128 among the sampled choices (8.044 ms), showing that a
single tile setting is not uniformly best. These are sampled settings, not
proof of globally optimal tuning.

![Sparsity structure](plots/structure.png)

At 768-square/10% with fourteen workers, uniform CSR takes 1.271 ms while the
imbalanced case takes 3.819 ms, about **3.00× longer**. The generator concentrates
nonzeros in the first one-eighth of rows. Static scheduling balances row counts,
not nonzero counts, so only a subset of row chunks carries most arithmetic.
Actual nnz is 58,823 versus 58,977, a small work-count difference retained in the
data. Banded inputs often improve locality, but the three structures do not
have exactly equal nnz; this is a structure comparison with that limitation.

## Working sets and roofline interpretation

![Working-set sweep](plots/working_set.png)

The dense logical footprint grows from 3 KiB at N=16 to 48 MiB at N=2,048,
crossing the guest's approximate cache-capacity references. Single-worker dense
throughput reaches 30.28 GFLOP/s at N=64 and declines to 15.33 GFLOP/s at N=2,048.
This is a gradual change, not a clean measured LLC-miss boundary. The N=2,048 CSR
logical footprint is about 32.3 MiB at its actual 1%-density input. Dense A stays
allocated during CSR runs, but the timed sparse kernel does not read it.

![Roofline interpretation](plots/roofline.png)

The streaming probe uses three 64 MiB arrays, exceeding the reported 24 MiB L3.
The following are medians of five runs:

| Workers | Useful streaming GB/s | Empirical non-FMA compute GFLOP/s |
|---:|---:|---:|
| 1 | 20.58 | 68.49 |
| 14 | 26.68 | 413.92 |

I use one useful-byte convention throughout. Dense intensity is
`2MKN / [4(MK+KN+MN)]`. CSR intensity is
`2nnzN / [8nnz + 8(M+1) + 4(KN+MN)]`, including indices and row offsets.
The streaming denominator is 12 useful bytes per element: two float32 input
reads and one output write. It is not physical controller traffic.

For a documented optimistic single-P-core FMA reference, 2 vector FMAs/cycle ×
8 lanes × 2 FLOPs × 4.7 GHz gives **150.4 GFLOP/s**. Intel documents the maximum
P-core turbo and the up-to-two 256-bit FMA configuration [1,2]. This assumes
that configuration at maximum turbo. It is not a measured clock or a practical
non-FMA matrix ceiling, and I do not multiply it by fourteen for the hybrid host.
The empirical non-FMA probe gives the more directly matched compute reference.

At N=2,048, dense modeled intensity is 341.33 FLOPs/useful byte and CSR is 5.08.
The one-worker achieved rates are 15.33 and 13.11 GFLOP/s, about 22.4% and 19.1%
of the matched empirical compute reference. With fourteen workers, CSR achieves
60.77 GFLOP/s versus a useful-byte model reference of 135.42 GFLOP/s. The gap
shows that these simple kernels leave performance headroom. It does **not**
prove that DRAM bandwidth is saturated: indexed accesses, repeated loads and
stores, dependency/reduction costs and scheduling are absent from the ideal model.

Small CSR points can exceed the streaming-derived memory line because their
data are reused in cache. This is not a roofline violation. The useful logical
bytes are a single-pass model, not measured per-call DRAM traffic. The plot
distinguishes footprints above 24 MiB; physical traffic and cache misses remain
unmeasured. `ROOFLINE_MODEL.md` gives the equations and limitations in full.

## Conversion amortization and negative cases

![Conversion costs](plots/conversion_amortization.png)

CSR conversion includes counting nonzeros, allocating offsets/indices/values,
and filling them. With dense time td, warm sparse time ts and conversion tc,
the modeled strict win is `tc + R*ts < R*td`. If ts < td, the smallest integer
reuse count is `floor(tc/(td-ts)) + 1`; otherwise conversion never amortizes
under that measured comparison.

| Shape / density | Dense µs | CSR µs | Conversion µs | Modeled minimum reuse |
|---|---:|---:|---:|---:|
| 64-square / 50% | 19.92 | 9.74 | 42.73 | 5 |
| 64-square / 75% | 17.71 | 13.70 | 34.17 | 9 |
| 1,024×768×128 / 50% | 9,048.22 | 5,512.45 | 7,895.78 | 3 |
| 1,024×768×128 / 75% | 9,593.48 | 7,838.69 | 5,732.18 | 4 |

For 64-square/50%, the warm sparse kernel is about twice as fast, but adding
conversion makes its modeled one-use cost **2.63×** the warm dense time. This
reverses a kernel-only recommendation. The calculation combines separately
measured conversion and warmed kernels; it is not a measured cold end-to-end
call, and conversion cache effects can change a real application's cost.

My negative cases therefore include dense CSR losing at 100%, short calls
slowing down with extra workers, column-layout gathers hurting CSR, uneven
rows hurting static scheduling, and conversion reversing a kernel-only win.

## AI-resilience checkpoint and limitations

Two misleading designs were corrected before collection: letting the dense
baseline skip zeros, and treating sparse dense-equivalent GFLOP/s as operations
actually executed. The dense path visits every k; all throughput tables separate
the two operation conventions.

The data review caught a further pitfall: **N=16 at requested 1% density has
nnz=0** for the fixed random seed. Reporting its very short CSR time as high
arithmetic throughput would be misleading. I preserve the original input and
timing, mark it as an empty-A control and exclude its zero-work CSR points from
FLOP/s and roofline plots. The actual density is recorded everywhere; I did not
replace the run or relabel it as a successful nonempty 1% SpMM measurement.

Other limits are fixed-seed inputs, five timing repeats rather than independent
matrix populations, sampled large-reference checks, simple dense blocking,
slightly different nnz across structures, unverified physical placement, and
uncontrolled host frequency/temperature. No BLAS, CUDA or GPU performance claim
is made. The optional GPU extension is outside the required CPU scope.

## Connection to course concepts and practical choice

The SIMD comparison tests data-level parallelism and the cost of contiguous
versus gathered accesses. Worker scaling tests thread-level parallelism,
parallel overhead and load balance. Tile/size results connect locality and
cache capacity to arithmetic intensity, while the roofline separates an ideal
memory/compute model from implementation costs. CSR demonstrates how a compact
representation removes arithmetic but introduces metadata; conversion adds an
amortization question that kernel-only timing misses. These are architectural
connections, not claims about specific lecture slide numbers.

For these implementations, low-density inputs favor CSR, but I would choose
worker count and layout by workload rather than automatically use fourteen
workers or column storage. Near the sampled density cross-over, I would compare
the actual required layout and reuse count, then include conversion. A faster
dense baseline or a different sparse structure requires a fresh cross-over
measurement.

## Reproducibility and sources

Original ZIP bytes, source snapshots and hashes are under `data/raw/`.
`scripts/analyze_a2.py` validates them before regenerating CSV tables and all
eight PNG/SVG figures. `README.md` documents build, collection and analysis;
`AI-USE.md` distinguishes my hands-on work from AI-generated implementation and
analysis. `RUBRIC-COVERAGE.md` maps the submitted evidence to the handout.

1. [Intel i7-12700H specifications](https://www.intel.com/content/www/us/en/products/sku/132228/intel-core-i712700h-processor-24m-cache-up-to-4-70-ghz/specifications.html).
2. [Intel AVX overview, AVX2 throughput note 3](https://www.intel.com/content/www/us/en/products/details/processors/xeon/features/advanced-vector-extensions-512.html).
3. [GCC 11 optimization options](https://gcc.gnu.org/onlinedocs/gcc-11.1.0/gcc/Optimize-Options.html).
4. ECSE 4320/6320 Track A course handout, Project A2, supplied with this assignment.

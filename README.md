# \# Advanced Computer Systems — Track A Performance Studies

# 

# \*\*Khalid Hassen · ECSE 4320/6320 · Fall 2026\*\*

# 

# I completed four related performance studies on my ASUS-TUF laptop: Linux CPU controls, dense versus sparse matrix multiplication, approximate membership filters, and concurrent data structures. Together, they examine how resource limits, representation, locality and synchronization change the amount of useful work a system can perform.

# 

# This README summarizes each project's findings, measurement environment, lecture connections, AI assistance and rubric evidence. The linked project reports contain the detailed methods, figures and limitations. Results come from my recorded laptop runs; software checks performed in the assistant's environment are kept separate from performance measurements.

# 

# \## Project guide

# 

# | Project | Main question | Detailed report | Main study |

# |---|---|---|---|

# | \[A1 — OS and CPU controls](A1\_OS\_CPU/) | How do affinity and aggregate CPU quotas interact? | \[A1 report](A1\_OS\_CPU/REPORT.md) | 18 conditions ×5 repeats = \*\*90 trials\*\* |

# | \[A2 — Matrix multiplication](A2\_MATRIX/) | When do sparse storage, SIMD and threading outperform a dense baseline? | \[A2 report](A2\_MATRIX/REPORT.md) | 257 matrix conditions ×5 repeats = \*\*1,285 matrix trials\*\*, plus \*\*20 reference-probe trials\*\* |

# | \[A3 — Membership filters](A3\_FILTERS/) | What are the tradeoffs among space, false positives, lookup speed and updates? | \[A3 report](A3\_FILTERS/REPORT.md) | 134 conditions ×5 predefined seeds = \*\*670 trials\*\* |

# | \[A4 — Concurrency and coherence](A4\_CONCURRENCY/) | How do lock granularity and counter layout affect correctness and scaling? | \[A4 report](A4\_CONCURRENCY/REPORT.md) | 165 conditions ×5 repeats = \*\*825 trials\*\* |

# 

# Pilot and calibration measurements are preserved separately and excluded from main performance summaries. The trial counts describe different workloads and observation types, not one combined statistical sample. The four folders contain \*\*27 figures\*\*: three for A1 and eight each for A2–A4. A1–A3 provide PNG/SVG pairs; A4 provides PNG figures.

# 

# \## Measurement environment

# 

# All four studies ran in \*\*Ubuntu under WSL2 on the same Windows laptop\*\*. None of these Track A studies is a native-Windows benchmark. Windows power-policy snapshots document the host's selected plan, while Linux records describe the guest execution environment.

# 

# | Item | Recorded environment and limits |

# |---|---|

# | Machine | ASUS-TUF; Intel Core i7-12700H |

# | Host CPU inventory | Windows reports 14 physical cores and 20 logical processors; WSL exposes guest CPUs 0–19 |

# | Linux environment | Ubuntu 22.04.3 LTS; kernel `6.18.58.1-microsoft-standard-WSL2` |

# | Main tools | G++ 11.4.0; Python 3.10.12; Linux affinity/cgroup tools; OpenMP for A2; sanitizer and race-tool workflows where applicable |

# | Guest memory/cache information | Approximately 7.6 GiB RAM exposed in A2/A3 records; 24 MiB reported LLC and 64-byte cache lines |

# | Power | Laptop plugged in as my setup condition; Windows Performance plan recorded before and after main collections |

# | Hardware-counter coverage | No measured PMU cycles/cache/branch/coherence series used in these results. A4's explicit capability probe returned unavailable. A1 uses actual OS accounting/statistics. |

# | Uncontrolled factors | Physical P-core/E-core/SMT placement, actual host frequency, temperature, competing host work and hypervisor scheduling |

# 

# A guest CPU ID is not proof of a physical-core assignment. The guest's displayed topology differs from the native hybrid-core layout. Similarly, Performance mode is a policy setting rather than a fixed-frequency lock, and the power endpoints do not establish continuous thermal stability. An older Windows build inventory is not presented as a fresh inventory for these December collections.

# 

# \### Project-specific execution choices

# 

# | Project | Build and placement policy | Timing and repetition policy |

# |---|---|---|

# | A1 | C++17, `-O3 -pthread`; four workers with affinity widths 1/2/4, plus a one-worker control; aggregate quotas 50%/100%/200%/unlimited | Fixed total work; steady-clock elapsed time, process CPU time and cgroup statistics; five timing repeats |

# | A2 | C++17, `-O3 -mavx2 -fopenmp`; automatic loop/SLP vectorization and FMA contraction disabled; explicit SIMD path; 1/2/4/8/14 guest workers | Calibrated repetitions, time per multiply; fixed seed 4320; five timing repeats |

# | A3 | C++17, `-O3 -march=native`; single-thread API pinned to guest CPU 0 | Warm repeated-query throughput, separate instrumented tails; five predefined input/hash seeds |

# | A4 | C++17, `-O3 -march=native -pthread`; 1/2/4/8/16 individually pinned guest workers; revision-3 semaphore coordinator | Fresh-table timed batches, separate sampled latency and empty-gate controls; five table seeds or five counter timing repeats |

# 

# A1's quotas are the manipulated variable. A2–A4 recorded no finite CPU cap in the inspected process/root cgroups. Actual flags, seeds, placement, power records and source snapshots are retained within each project's raw archives.

# 

# \## A1 — CPU affinity and aggregate CPU quotas

# 

# I tested two Linux mechanisms and their interaction using a fixed integer-compute workload. Affinity limits where workers may execute; a cgroup quota limits their aggregate CPU time over a replenishment period. The workload was held at \*\*2,186,110,112 total iterations\*\* across all main conditions rather than increased when adding workers.

# 

# \### Findings

# 

# Median elapsed times for the same four-worker workload, across five repeats:

# 

# | Aggregate quota | One allowed guest CPU | Two allowed guest CPUs | Four allowed guest CPUs |

# |---|---:|---:|---:|

# | Unlimited | 2.118 s | 1.100 s | 0.553 s |

# | 50% | 4.213 s | 4.246 s | 4.321 s |

# | 100% | 2.147 s | 2.118 s | 2.158 s |

# | 200% | 2.078 s | 1.103 s | 1.065 s |

# 

# Without a quota, widening affinity from one to four guest CPUs produced a \*\*3.83×\*\* ratio-of-medians speedup. At a 100% quota, all affinity widths stayed near 2.1 seconds. More allowed CPUs provided little benefit when the shared execution budget was about one CPU-time equivalent.

# 

# The OS evidence supports the interpretation: with four allowed CPUs, median throttled-period counts were 44 at 50%, 22 at 100% and 10 at 200%, versus zero without a quota. Process CPU/elapsed ratios also tracked available execution budget. These are accounting ratios, not CPU frequencies or verified physical-core counts. The cgroup counters bracket the full subprocess, a wider interval than the timed work section.

# 

# \*\*Measured negative case:\*\* one worker gained no consistent benefit from permission to use four CPUs or from a quota above one CPU-time equivalent. Wider permission does not create application parallelism. The design also addresses a plausible benchmark error: a 100% aggregate quota is not one full CPU for every worker.

# 

# Evidence: \[three figures](A1\_OS\_CPU/plots/), \[trial/summary tables and validation](A1\_OS\_CPU/data/processed/), \[original archives](A1\_OS\_CPU/data/raw/) and \[rubric mapping](A1\_OS\_CPU/RUBRIC-COVERAGE.md).

# 

# \## A2 — Dense versus sparse matrix multiplication

# 

# I compared a simple blocked dense GEMM with a CSR sparse-A ×dense-B kernel, separating scalar/SIMD execution from threading. The study varied density, square/rectangular shape, size, layout, tile size, sparsity structure and reuse. The kernels are project implementations, not optimized BLAS baselines.

# 

# \### Findings

# 

# For 768-square dense multiplication at 1% density:

# 

# | Execution mode | Median time per multiply | Speedup over scalar, one worker |

# |---|---:|---:|

# | Scalar, one worker | 178.395 ms | 1.00× |

# | SIMD, one worker | 47.397 ms | 3.76× |

# | Scalar, fourteen workers | 30.315 ms | 5.88× |

# | SIMD, fourteen workers | 8.198 ms | 21.76× |

# 

# These are ratios of medians. SIMD and threading contribute separately; the combined result should not be described as a SIMD-only gain.

# 

# \- \*\*Density changes the winner.\*\* For the tested row-major, one-worker AVX2 baseline, CSR won the median comparison at the approximately 75% density sample and lost at 100% in all three shapes. This brackets a sampled crossing, not an exact universal threshold; some observed timing ranges overlap.

# \- \*\*Less work can expose parallel overhead.\*\* For rectangular 1%-density CSR, fourteen SIMD workers took 0.277 ms versus 0.113 ms with one, about \*\*2.46× as long\*\*.

# \- \*\*Layout is workload-dependent.\*\* In that rectangular case, column layout reduced dense time from 9.798 to 7.205 ms but increased CSR time from 0.113 to 0.740 ms. The CSR path uses indexed gathers/reductions; this is code-supported interpretation rather than measured cache-miss attribution.

# \- \*\*Static row scheduling can leave work unbalanced.\*\* At 768-square/10% with fourteen workers, imbalanced CSR took \*\*3.00×\*\* the uniform case, with the small actual-nnz difference retained.

# \- \*\*Conversion can reverse a warm-kernel win.\*\* For 64-square/50%, the additive conversion model required five uses to amortize conversion. Its modeled one-use cost was \*\*2.63×\*\* the warm dense time. This is not a directly timed cold end-to-end call.

# \- \*\*The roofline is a qualified model.\*\* Useful streaming bandwidth medians were 20.58 GB/s with one worker and 26.68 GB/s with fourteen. Empirical non-FMA compute probes provided matched references. Logical useful bytes are not measured DRAM traffic, and cache-resident points are not bound by a streaming-memory line.

# 

# \*\*Retained misleading case:\*\* N=16 at requested 1% density generated an A matrix with zero nonzeros for the fixed seed. Its timing remains an empty-A control, but its zero-work sparse FLOP/s and roofline points are excluded. Dense-equivalent operation counts are also kept distinct from actual sparse algorithm FLOP counts.

# 

# All 1,285 matrix and 20 reference-probe trials passed recorded checks and analysis validation, including 1,606 main-session raw-file hashes. Large matrix reference checks are sampled rather than exhaustive; small Python-reference tests compute every output.

# 

# Evidence: \[eight figures](A2\_MATRIX/plots/), \[main tables and validation](A2\_MATRIX/data/processed/a2-main-20261206-173651-313888/), \[roofline model](A2\_MATRIX/ROOFLINE\_MODEL.md) and \[rubric mapping](A2\_MATRIX/RUBRIC-COVERAGE.md).

# 

# \## A3 — Approximate membership filters

# 

# I compared a blocked Bloom filter, a static XOR filter and a dynamic Cuckoo filter. The experiment separates allocated bits per accepted key, measured false-positive rate, bulk lookup, instrumented tails, construction and update behavior. Lookup studies cover 1M/5M/10M attempted keys, three accuracy goals, three negative-query shares and packed fingerprint-width controls.

# 

# \### Findings

# 

# At \*\*1M keys, a 1% accuracy goal and 90% negative timing queries\*\*, the five-seed medians were:

# 

# | Filter | Allocated bits/key | Measured false-positive rate | Bulk lookup | Build time |

# |---|---:|---:|---:|---:|

# | Blocked Bloom | 12.46 | 0.5192% | 43.11 Mqueries/s | 0.0136 s |

# | XOR, 7-bit | 9.10 | 0.7851% | 70.78 Mqueries/s | 0.1128 s |

# | Cuckoo, 10-bit | 20.97 | 0.3725% | 40.89 Mqueries/s | 0.0242 s |

# 

# XOR used the least space and had the fastest median bulk lookup in this slice, but paid more construction work and allowed more false positives than Bloom. All met the same ceiling; they did not achieve equal FPR. A static set's lifetime matters when deciding whether construction can be amortized.

# 

# \- \*\*Sizing must be checked against observed accuracy.\*\* The unchanged original Bloom sizing diagnostic measured \*\*0.16345% FPR\*\* at a 0.1% goal. A larger main allocation measured \*\*0.06115%\*\* at 1M keys. Both the miss and extra space cost remain visible.

# \- \*\*Requested load is not achieved load.\*\* At 98.5% requested initial load, the smaller 12-bit Cuckoo table reached about \*\*97.91%\*\*. Its subsequent pressure batch rejected a median \*\*79.79%\*\* of attempted insertions. Correctness PASS means accepted keys were preserved, not that every insertion succeeded.

# \- \*\*Bulk throughput and tails answer different questions.\*\* At the table's profile, median p95/p99 were 59/67 ns for Bloom, 49/103 ns for XOR and 53/82 ns for Cuckoo. The best bulk rate did not give the smallest p99. Instrumented samples retain timestamp/wrapper overhead.

# \- \*\*Deletion needs an exact precondition.\*\* A positive filter answer can be a false positive. The benchmark authorizes Cuckoo deletion using an exact accepted-key ledger, preserves fingerprint multiplicity and rolls back failed insertion mutations. Treating approximate membership as proof of insertion is an explicit misuse witness.

# 

# The main audit accepted 670 trials and 837 raw-file hashes. Five predefined seed populations are used rather than treating repeated query mixes as independent input sets. Per-trial Wilson FPR intervals and across-seed timing ranges describe different uncertainty sources. Hardware cache/branch events were not collected. The API is single-threaded, so no read-only thread-scaling result is claimed.

# 

# Evidence: \[eight figures](A3\_FILTERS/plots/), \[main data and validation](A3\_FILTERS/data/processed/a3-main-20261207-181836-204634/), \[original archives](A3\_FILTERS/data/raw/) and \[rubric mapping](A3\_FILTERS/RUBRIC-COVERAGE.md).

# 

# \## A4 — Concurrent data structures and memory coherence

# 

# I compared an integer-key hash table protected by one global mutex with the same layout protected by 64 lock stripes. The study includes lookup-only, fresh insert-only, update-heavy and mixed 70% read /30% attempted-write workloads, plus hot-key mixed access. Key universes are 10k/100k/1M and guest-worker counts are 1/2/4/8/16. N denotes the key universe and attempts per round, not an identical resident population for every workload.

# 

# \### Findings

# 

# At \*\*one million keys\*\*, median throughput was:

# 

# | Workload | Global mutex, 1 worker | Global mutex, 16 | Striped, 1 | Striped, 16 | Striped own-baseline speedup |

# |---|---:|---:|---:|---:|---:|

# | Lookup | 12.56 Mops/s | 2.10 Mops/s | 12.50 Mops/s | 30.63 Mops/s | 2.45× |

# | Insert | 6.95 Mops/s | 0.94 Mops/s | 6.89 Mops/s | 14.91 Mops/s | 1.99× |

# | Update-heavy | 9.82 Mops/s | 1.65 Mops/s | 9.48 Mops/s | 25.48 Mops/s | 2.55× |

# | Mixed | 10.99 Mops/s | 1.82 Mops/s | 11.49 Mops/s | 29.50 Mops/s | 2.75× |

# 

# Mops/s counts attempts, including unsuccessful duplicate insertions/absent erasures where applicable. The last column summarizes paired repeat/seed ratios, so it need not equal the ratio of the displayed medians.

# 

# At sixteen workers, striped lookup's paired advantage over the global mutex was \*\*14.38×\*\*, whereas its own-baseline parallel speedup was \*\*2.45×\*\*. The larger ratio includes the global baseline's degradation and must not be called a 14.38× speedup over one worker.

# 

# \- \*\*More workers can lose.\*\* At 10k keys, striped lookup peaked at 47.87 Mops/s with four workers and fell to 35.16 at sixteen, about 26.5% below that peak. Separately measured empty-gate times show that small batches are sensitive to launch/completion costs; they are not subtracted or called exact additive overhead fractions.

# \- \*\*Padding helps independent counters under concurrent updates.\*\* Paired padded/packed atomic-throughput ratios were \*\*14.35× at eight workers\*\* and \*\*13.26× at sixteen\*\*, versus \*\*0.95× with one worker\*\*. Packed counters occupy one 64-byte line through eight workers and two at sixteen. The shared-address control remains true contention. These timings do not measure HITM or coherence transfers.

# \- \*\*Hot keys change several effects together.\*\* At 1M keys and sixteen workers, striped mixed throughput was 40.13 Mops/s for hot access versus 29.50 for uniform access. At 100k it was lower for hot access. Locality and hit/success behavior change alongside contention, so this does not isolate a pure lock penalty.

# \- \*\*Synchronization affects measured tails.\*\* At 100k keys for uniform mixed access, global-mutex median trial p99 increased from 261 ns at one worker to 56,540 ns at sixteen; striped p99 rose from 220 to 1,183 ns. These are separate instrumented-pass measurements with retained baselines.

# 

# All 825 main trials and 1,045 raw-file hashes passed validation. Native and ASan/UBSan tests passed, and standard plus 16-worker extended Helgrind suites reported zero errors with default suppressions. TSan compiled but could not initialize in the main session. The earlier pilot's successful TSan result is separate. The workflow retains 126 Python sequential/trace oracle cases and 52 bounded histories; these are evidence for tested behavior, not an exhaustive concurrency proof.

# 

# The two failed pre-main coordinator attempts and their original diagnostics remain preserved. Revision 3 uses POSIX semaphores for ready/start/done coordination without adding application warning suppressions. Main and pilot coordinator timings are not pooled. Unavailable PMU events and short-batch CPU-accounting anomalies are documented rather than converted into measured cycles, cache misses or physical utilization.

# 

# Evidence: \[eight figures](A4\_CONCURRENCY/plots/), \[main data and validation](A4\_CONCURRENCY/data/processed/a4-main-20261211-204108-972541/), \[original archives and diagnostics](A4\_CONCURRENCY/data/raw/) and \[rubric mapping](A4\_CONCURRENCY/RUBRIC.md).

# 

# \## Connections to the lectures

# 

# The references below use \*\*PDF page numbers, counting the title page as page 1\*\*. I checked these against the supplied lecture PDFs. The PDFs are course references, not assumed repository files; the project links lead to the experimental evidence.

# 

# | Lecture source | Concepts and pages | Connection to my projects |

# |---|---|---|

# | `Introduction.pdf` | Engineering loop, p.7; systems-thinking toolkit, p.8 | All four studies follow workload → measurement → bottleneck → mechanism → remeasurement. A1 tests interacting limits, A2 tests representation and parallelism, A3 tests accuracy/space/update tradeoffs, and A4 tests synchronization. Negative cases prevent a proposed optimization from being accepted on intuition alone. |

# | `Thread 1-1-1.pdf` | Dependencies, uncertainty and resource contention, pp.3–4; superscalar issue, p.17; limits of available ILP, p.21 | A1's per-worker recurrence contains a dependency chain, while independent workers expose another source of parallelism. A2 compares independent output work with reduction/gather paths. These relate to available parallelism, but neither project directly measures instruction-window size or superscalar issue rate. |

# | `Thread 1-1-2.pdf` | Repeated elementwise work and imperfect SIMD scaling, pp.3–5; SMT/shared resources, pp.8–11; Amdahl's Law and bottleneck targeting, pp.14–15 | A2 separates SIMD-only, threading-only and combined gains. A1 shows that wider affinity cannot overcome an aggregate quota or create additional workers. A4's striped table scales better than a global mutex, yet small batches regress with more workers. Guest CPU counts are not verified physical-core counts, and A4's effective Amdahl fraction is not measured lock time. |

# | `Thread 1-1-3.pdf` | CPU latency versus GPU throughput, p.2; SIMT, p.3; latency hiding and occupancy, pp.8–9 | A3/A4 distinguish bulk throughput from instrumented per-operation tails: the best bulk rate need not give the smallest p99. The GPU material provides conceptual context for parallelism and latency hiding; no GPU, CUDA, warp or occupancy experiment was performed. |

# | `Thread 1-2-1.pdf` | Temporal/spatial locality, p.3; write policies, p.7; hit latency/miss rate/miss penalty, p.9; translation, p.10; software access patterns and cache tradeoffs, pp.11–12 | A2's layout/tiling and working-set sweeps, A3's blocked/packed filters and A4's hot-key workloads connect software layout to locality. A4's counter spacing tests the performance consequence of independent updates sharing cache-line storage. Cache/coherence mechanisms help interpret results, but no measured miss rate, TLB rate or HITM count is inferred from timing alone. |

# | `Thread 1-2-2.pdf` | Little's Law, p.9; concurrency and waiting, p.10; roofline, p.13 | A2 uses arithmetic intensity, useful streaming bandwidth and compute references for a qualified roofline. A4 demonstrates that more workers can add waiting and reduce throughput. These CPU batches do not directly measure outstanding memory requests; Little's Law is background context rather than a reported hardware-concurrency estimate. |

# | `Thread 1-2-3.pdf` | NAND read/program/erase asymmetry, p.5; update organization, p.7; reclaiming free space, p.9 | This lecture provides storage context for workload-dependent costs, but the four Track A projects do not measure SSD/NAND behavior. A3's filter and A4's index could support a storage system; their in-memory results do not establish flash latency, garbage collection or write amplification. |

# | `Thread 1-3-1.pdf` | Data-movement costs and interconnects, pp.2–3; software data-path overhead, p.7 | A2 shows that avoiding arithmetic introduces index traffic, gathers and conversion costs. A3 includes construction/storage costs alongside query rate. A4 separates bulk operation time from untimed setup and retains coordination controls. The networking example motivates accounting for software overhead; no NIC, RDMA or network data-path benchmark was run. |

# | `Thread 1-3-2.pdf` | NUMA placement, p.2; migration amortization, p.4; page-size tradeoffs, p.5; allocation/fragmentation/metadata overhead, p.6 | A2's conversion-reuse model and A3's construction-reuse model apply the same one-time-cost versus repeated-savings reasoning as migration amortization. A4 includes inner-bucket growth in insertion timing. CPU affinity is kept distinct from memory placement: no remote-NUMA or huge-page benefit is claimed in these four studies. |

# | `Thread 1-3-3.pdf` | Node width/granularity, pp.4,10; LSM organization, p.14; Bloom filters, p.17; index selection by workload/hardware, pp.22–23 | A3 directly tests the Bloom-filter tradeoff: definite negative answers, possible false positives, measured space and accuracy. XOR/Cuckoo extend that comparison with static construction and dynamic deletion contracts. A4 directly tests a hash-table point-lookup/update workload. Their results support workload-specific selection, but no B-tree/LSM performance comparison or range-query result is claimed. |

# 

# \### How each project applies the lecture ideas

# 

# \- \*\*A1 — Resource permission versus useful parallelism:\*\* the 3.83× unlimited-quota affinity gain contrasts with nearly unchanged time under a 100% quota. This applies the bottleneck reasoning in `Introduction.pdf`, p.8, and `Thread 1-1-2.pdf`, pp.14–15. The single-worker control shows why permission to execute on more CPUs is not additional application parallelism.

# \- \*\*A2 — Data-level parallelism, locality and amortization:\*\* separate SIMD/thread modes connect to `Thread 1-1-2.pdf`, pp.3–5; layout/tiling connects to `Thread 1-2-1.pdf`, pp.3,11; the roofline connects to `Thread 1-2-2.pdf`, p.13. Conversion can reverse a warm sparse-kernel win, applying the toolkit's amortization principle (`Introduction.pdf`, p.8).

# \- \*\*A3 — Approximate indexing and workload-specific choice:\*\* the BPE/FPR curve and retained Bloom sizing miss make the tradeoff on `Thread 1-3-3.pdf`, p.17 measurable. Static XOR build cost versus dynamic Cuckoo updates applies the workload-selection principle on pp.22–23. The comparison uses achieved accuracy and actual occupancy rather than assuming requested settings guarantee results.

# \- \*\*A4 — Shared resources and scaling limits:\*\* global locking, striping and small-N regression apply the shared-resource and Amdahl discussion in `Thread 1-1-2.pdf`, pp.11,14–15. Packed/padded/shared counter controls distinguish independent data sharing a line from genuine contention on one word. This is an experimental extension of the lecture's shared-resource/locality themes, not a claim that the supplied slides contain a dedicated false-sharing benchmark.

# 

# \## AI use and my contribution

# 

# I used \*\*OpenAI ChatGPT/Codex\*\* for experiment planning, most implementation and collection code, automated reference/validation checks, debugging support, analysis, plotting and report/documentation drafts. The Python reference checks and C++ implementations are separate cross-checks, but both were AI-written. I do not present them as independently human-authored validation.

# 

# My contribution was carrying out the experimental work on my laptop: preparing the Windows/WSL environment and folders, compiling the programs, running the supplied correctness checks, completing pilots and repeated main studies, checking power settings, collecting the original logs/archives, and providing the outputs for review. I reran workflows when blocked and captured the diagnostics needed to resolve those failures. Those hands-on actions produced the actual measurements in this repository. First-person wording identifies my project and experiments; it does not imply that I independently wrote every script or paragraph.

# 

# | Project | AI assistance | Checks, corrections and limitations retained |

# |---|---|---|

# | A1 | Workload/reference implementation, cgroup collection, analysis, plots and prose | Fixed total work; aggregate rather than per-thread quotas; actual settings and accounting; one-worker negative control |

# | A2 | Dense/CSR kernels, explicit SIMD paths, reference/probe checks, sweep/roofline analysis and figures | Dense baseline does not skip zeros; actual versus dense-equivalent FLOPs separated; empty-A control retained; conversion and sparse-threading losses reported |

# | A3 | Packed filters, update/rollback checks, seed/oracle design, accuracy/tail analysis and plots | Original Bloom sizing miss retained; requested/actual load separated; false-positive deletion misuse guarded; accepted-set PASS distinguished from insertion success |

# | A4 | Concurrent table/tests, coordinator corrections, full-worker workflow, byte/history audit, analysis and report | Failed pre-main launches retained; main TSan unavailability distinguished from Helgrind pass; false sharing separated from true sharing; strategy advantage separated from parallel speedup |

# 

# Predictions inside the original archives were recorded before their respective collections. Main-study predictions followed pilot review, including A3's sizing adaptation; they are not claimed as predictions made before all observations. I remain responsible for reviewing, understanding and explaining the submitted methods, code, figures and conclusions.

# 

# Detailed disclosures: \[A1](A1\_OS\_CPU/AI-USE.md), \[A2](A2\_MATRIX/AI-USE.md), \[A3](A3\_FILTERS/AI-USE.md) and \[A4](A4\_CONCURRENCY/AI-USE.md).

# 

# \## Rubric evidence by project

# 

# The following weights come from the supplied Track A handout. They map requirements to submitted evidence; they are \*\*not awarded points, a predicted grade or a claim that every limitation earns full credit\*\*. Detailed maps are linked in each project section.

# 

# \### A1 — 100 possible points

# 

# | Category | Weight | Evidence and limits |

# |---|---:|---|

# | Technical depth | 25 | Two mechanisms, factorial interaction and one-worker control; one integer workload rather than a general workload survey |

# | Experimental rigor | 25 | 18 conditions/five repeats, fixed work, shuffled order, actual settings, correctness, source snapshots and power records; host clock/isolation uncontrolled |

# | Analysis and insight | 30 | Affinity/quota interaction, accounting, throttling and negative case; accounting windows and WSL limits explained |

# | AI-use/reproducibility | 10 | Disclosure, preserved predictions/raw archives, source and scripts, corrected quota/work-size pitfall; executable bytes not shipped |

# | Clarity and presentation | 10 | Detailed report, three figures, units, tables, variation and limitations |

# 

# \### A2 — 190 possible points, plus optional GPU bonus

# 

# | Category | Weight | Evidence and limits |

# |---|---:|---|

# | Implementation correctness | 60 | Dense and CSR kernels, separated scalar/SIMD paths, row-owned OpenMP writes, reference tests and per-process checks; large outputs use sampled references |

# | Experimental design | 35 | Density/shape/size/layout/tile/structure/worker sweeps; controlled fixed-seed repeats; unverified physical placement and host thermal state |

# | Break-even and roofline analysis | 45 | Sampled density crossing, arithmetic-intensity/reference probes, working sets and conversion model; no exact universal threshold or physical-traffic measurement |

# | Reproducibility and AI-use | 20 | Original archives/hashes, source, build/run/analyze scripts, dependencies, disclosure and negative cases |

# | Report quality | 30 | Eight figures, equations, uncertainty, architectural interpretation and practical tradeoffs |

# 

# The optional GPU/CUDA comparison was not attempted and is not required for the CPU-only scope.

# 

# \### A3 — 180 possible points

# 

# | Category | Weight | Evidence and limits |

# |---|---:|---|

# | Implementation | 60 | Blocked Bloom plus XOR/Cuckoo, real packed widths, invariants, rollback/deletion controls and native/Python/sanitizer checks; single-thread API |

# | Experiment design | 35 | Five declared seeds, size/accuracy/negative-share/width sweeps and two dynamic capacities; achieved accuracy/load distinguished from targets |

# | Performance results | 40 | Eight figures, throughput, raw p95/p99, build space/cost, update rates, failures and relocations; instrumented/short-batch limits disclosed |

# | Analysis and insight | 30 | BPE/FPR tradeoffs, static amortization, saturation, packing/locality hypotheses and sizing failure; no hardware cache/branch attribution |

# | Reproducibility and AI-use | 15 | Original pilot/main bytes and manifests, reproducible scripts, processed tables, dependencies, disclosure and pitfalls |

# 

# Read-only thread scaling is conditional on implementing concurrency in the handout; A3 has a single-thread API and makes no scaling claim.

# 

# \### A4 — 130 possible points

# 

# | Category | Weight | Evidence and limits |

# |---|---:|---|

# | Correctness and implementation | 25 | Insert/find/erase, bucket ownership, duplicate and lifetime invariants, stress/oracles and bounded histories; no exhaustive concurrency proof |

# | Synchronization comparison | 25 | Global-mutex baseline versus 64 stripes; four workloads, three universes, five worker counts, throughput and qualified speedup |

# | Stress/race/false-sharing tests | 20 | Standard/extended Helgrind passes, native/ASan/UBSan tests, packed/padded/shared counters and one-worker control; main TSan unavailable, leak checking disabled |

# | Experimental rigor | 20 | 165 conditions/five repeats, seeds, calibrated amounts, affinity, raw samples/baselines, power/cgroup evidence and hashes; host execution resources uncontrolled |

# | Analysis and insight | 25 | Contention, hot-key tradeoffs, false versus true sharing, tails, coordination and Amdahl context; PMU events unavailable |

# | Report and AI-use quality | 15 | Report, eight plots, source/scripts/raw/processed evidence and honest authorship disclosure |

# 

# \### Common requirements

# 

# | Requirement | Evidence across the four folders |

# |---|---|

# | Reproducible repository | Source, build/run/analysis scripts, dependency files, raw archives, processed tables, figures and reports |

# | Hypotheses and controlled method | Original predictions, separate pilots, flags/environment, placement, power snapshots, repetitions and explicitly limited host controls |

# | Correctness/sanity checks | Workload references, matrix checks, membership/update invariants, concurrent stress/history checks and raw-data arithmetic audits, each with its stated scope |

# | Negative or misleading case | A1's one-worker/wide-affinity result; A2's short sparse/threading and empty-A cases; A3's sizing miss and saturation; A4's small-N regression and sharing controls |

# | Honest missing evidence | No invented hardware counters, physical-core assignments, fixed clocks, exhaustive large-output checks or successful main TSan run |

# | AI-use transparency | Dedicated disclosures distinguish laptop execution/data collection from AI-generated implementation, checks, analysis and prose |

# 

# \## Repository organization and reproduction

# 

# Place this README at the repository root beside the four extracted project folders. Keep their individual README and report files.

# 

# | Root path | Purpose |

# |---|---|

# | `README.md` | This cross-project overview |

# | `A1\_OS\_CPU/` | CPU affinity/quota study |

# | `A2\_MATRIX/` | Dense/CSR, SIMD/threading and roofline study |

# | `A3\_FILTERS/` | Bloom/XOR/Cuckoo accuracy and performance study |

# | `A4\_CONCURRENCY/` | Lock striping, concurrent correctness and sharing study |

# 

# Each project contains `src/`, `scripts/`, `data/raw/`, `data/processed/`, `plots/`, `README.md`, `REPORT.md`, `AI-USE.md` and `requirements.txt`, plus project-specific design/rubric documents. The raw ZIPs are intentional measurement evidence: \*\*keep them compressed and byte-identical\*\*. Extract the outer submission ZIPs to get these project folders, but do not replace raw archive manifests after changing or normalizing data. Raw-path Git attributes protect the original bytes. Do not commit locally generated `bin/`, `.venv/` or Python cache directories.

# 

# \### Regenerate the submitted analyses

# 

# Run in \*\*WSL/Linux\*\*, from the repository root. All four projects currently use the same direct plotting dependency, Matplotlib; the command below installs it from the included A1 dependency file.

# 

# ```bash

# cd \~/track-a

# python3 -m venv .venv

# source .venv/bin/activate

# python -m pip install -r A1\_OS\_CPU/requirements.txt

# 

# python A1\_OS\_CPU/scripts/analyze\_a1.py

# python A2\_MATRIX/scripts/analyze\_a2.py

# python A3\_FILTERS/scripts/analyze\_a3.py

# python -B A4\_CONCURRENCY/scripts/analyze\_a4.py

# ```

# 

# If Ubuntu lacks `venv`, install `python3-venv` first. These commands analyze the preserved results; they do not start new performance collections. The scripts check their documented provenance, coverage and numerical identities before regenerating derived tables/figures. Their validation scopes differ and are not interchangeable proofs. A4's independent trace reconstruction can take a few minutes. New collections require the tools and controls in each project's README and must remain separate from the submitted sessions.

# 

# The studies show that allocating more resources, reducing arithmetic or shrinking a representation can move the bottleneck instead of removing it. Their conclusions depend on the workload, implementation, accounting units and measurement controls. I retain negative results and capability failures where the available evidence does not support a stronger claim.




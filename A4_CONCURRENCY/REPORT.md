# A4 — Concurrent hash indexing and shared-memory performance

Khalid Hassen · ECSE4320/6320 Track A · Main collection: December 11, 2026

## Purpose and result

I studied how synchronization and data placement affect a concurrent integer-key index. I compared a global mutex with 64 lock stripes using lookup, fresh insertion, update-heavy and mixed workloads. I then compared independent atomic counters packed into shared cache lines with counters separated by 64 bytes. A shared-address atomic counter provided a true-contention control.

The completed main study contains **165 conditions and 825 trials**. Validation accepted all trials and **1,045 raw-file hashes**, matched the installed source to the collection snapshots, and checked coverage, input seeds, operation counts, placement and latency quantiles. Native and ASan/UBSan tests passed. Both standard and 16-worker extended Helgrind suites reported zero errors using their default suppressions. The main TSan executables built but could not initialize; hardware PMU events were unavailable.

Striping improved multithreaded throughput relative to the global mutex, but the improvement over its own one-worker baseline was much smaller. More workers did not always help, especially at 10,000 keys. Padding helped independent counters strongly with multiple workers, while the shared-address control remained contended. These results connect synchronization, cache-line sharing and parallel overhead rather than showing unlimited scaling.

## Environment and experimental controls

| Item | Recorded setup |
|---|---|
| Laptop/processor | ASUS-TUF; Intel Core i7-12700H |
| Execution environment | Ubuntu 22.04.3 LTS under Windows WSL2 |
| Kernel | `6.18.58.1-microsoft-standard-WSL2` |
| Compiler | g++ 11.4.0; C++17, `-O3 -march=native -pthread -Wall -Wextra -Wpedantic` |
| Python | 3.10.12 |
| Guest CPU allowance | IDs 0–19; worker counts 1,2,4,8,16 |
| Placement | First T allowed guest CPUs; one pinned worker per guest CPU, placement verified |
| Guest cache metadata | 64-byte lines; 24 MiB last-level cache reported |
| Available guest memory at start | 7,275,425,792 bytes, about 6.78 GiB |
| Quota evidence | Process/root `cpu.max = max 100000`; zero recorded throttling before/after |
| Windows power scheme | Performance recorded before and after |
| Session window | December 11, 20:41:09–20:56:22 Eastern; about 15 minutes |

The laptop was plugged in for the workflow. The before/after power records establish the selected scheme at those endpoints, not continuous thermal or frequency stability. Guest CPU IDs and reported sibling/cache metadata do not verify native P-core/E-core/SMT placement. Sixteen guest workers therefore do not mean sixteen independent physical cores. Windows host temperature, actual clock frequency and competing host work were not logged or isolated. I do not reuse an older Windows build inventory as if it were captured for this session.

## Structure, operations and safety

The index uses a fixed outer directory of buckets, with a vector of key/value entries in each bucket. Both keys and values are 64-bit integers. The bucket count is a power of two at least approximately half the key universe, with a minimum of four. The same layout and hashing are used for both synchronization strategies. The baseline has one mutex for the whole table; the second strategy uses 64 mutexes, mapping each bucket to exactly one stripe. Locks are aligned to 64 bytes.

`insert` adds a key only if absent and preserves the existing value on duplicate insertion. `find` returns a copied value. `erase` removes a matching entry by moving the bucket's last entry into its position and popping the vector. Every operation, including reads, holds the bucket's owning mutex. An insertion may grow an inner vector under that mutex. The outer directory never rehashes during concurrent work, and no pointer or reference into a bucket escapes the API.

The central invariants are that each key is in its hashed bucket, no bucket contains a duplicate key, and every access to a bucket uses its one owning lock. A call takes only one table lock, so there is no table-lock ordering cycle. RAII releases the lock on normal return or exception. Tables and their storage are destroyed after the workers join. Snapshots are explicitly quiescent, after joining; they are not a concurrent iteration API. No shared mutable global size counter is updated under unrelated stripe locks.

These choices address a concurrency pitfall that an AI-generated implementation could miss: protecting different buckets does not protect a shared size field, nor does locking writers make unlocked reads safe when a bucket vector reallocates. A final size alone also cannot establish correct return values. The implementation avoids pointer escape and the tests check more than the final count. Lock alignment reduces sharing among lock objects, but it does not prove that all allocator or bucket metadata are free from false sharing.

## Workload, timing and statistics

| Family | Conditions | Definition |
|---|---:|---|
| Uniform table | 120 | 3 key universes ×5 worker counts ×2 strategies ×4 workloads |
| Hot mixed table | 30 | Same sizes/workers/strategies; 90% accesses to 64 logical keys |
| Atomic layout | 15 | 5 worker counts ×packed/padded/shared address |

Each condition has five trials. The key universes are 10,000, 100,000 and 1,000,000. N means the key universe and total attempted operations per table round, not the resident size for every workload. Lookup starts with N entries and queries present/absent keys in roughly equal proportions. Insert starts empty and inserts N distinct keys, with every attempt required to succeed. Update-heavy starts with N/2 entries and uses 20% find /40% insert /40% erase. Mixed also starts at N/2 and uses 70% find /15% insert /15% erase. The latter is 70% reads and 30% attempted writes; unsuccessful duplicate insertions and absent erasures remain part of its operation count.

Five predeclared 64-bit table seeds are shared across conditions in each repeat. The global trace is shuffled and partitioned among workers. Strategies receive matching input traces, but successful mixed operations and final states may differ because schedules differ. The counter has no randomized input and uses five timing repeats. Condition order is shuffled within repeats. One warmup is excluded. Calibration targets 0.15 seconds of summed timed work, capped at 256 table rounds or 50 million increments per worker. Selected amounts can differ by condition, remain fixed across its five trials, and are retained. All repeats, including slow ones, remain in the analysis.

Every timed table round uses a fresh table. Construction, prefill, thread creation, pinning, waiting until ready, joining, snapshots and validation are outside the batch timer. The timer includes start release, the operation loop and completion wait. The operation loop includes hashing, mutexes, bucket traversal/allocation where applicable, dispatch, result flags and local statistics. Thus throughput describes this complete benchmark batch, not isolated instruction execution or an indefinitely warmed service.

A separate fresh-table pass samples up to 256 operation latencies per worker across the trace. It records raw nanoseconds and interleaved timestamp/wrapper baselines. The p95/p99 figures use nearest-rank quantiles of those samples, including instrumentation and lock waiting. They are neither pure cache latency nor percentiles from the throughput loop. No baseline or quantile is subtracted.

Figures use median centers and observed min–max bands across five trials, not confidence intervals. For speedup and strategy comparisons, each ratio pairs the same repeat/seed, then the five ratios are summarized. A median of ratios need not equal a ratio of median throughputs. Trial quantiles are summarized without pooling raw samples across trials. Main medians exclude pilot, calibration and software-smoke results.

Pre-collection predictions were saved in the main archive's `predictions.txt`. They were informed by the earlier 96-trial pilot: stripe gains might flatten, global locking might regress, padding might help but not at every worker count, hot keys could combine locality and contention, and overhead could dominate small batches. These were pilot-informed predictions, not blind predictions made before any measurements.

## Throughput and parallel scaling

![Uniform table throughput](plots/table_throughput.png)

The following values are median **million attempted operations per second**. The last column is the median paired speedup of striped throughput over its own one-worker throughput.

| Workload, N=1,000,000 | Global: 1 worker | Global: 16 | Striped: 1 | Striped: 16 | Striped own-baseline speedup |
|---|---:|---:|---:|---:|---:|
| lookup | 12.56 | 2.10 | 12.50 | 30.63 | 2.45× |
| insert | 6.95 | 0.94 | 6.89 | 14.91 | 1.99× |
| update | 9.82 | 1.65 | 9.48 | 25.48 | 2.55× |
| mixed | 10.99 | 1.82 | 11.49 | 29.50 | 2.75× |

At one million keys, striped lookup reached 30.63 million attempts/s at sixteen workers, compared with 12.50 at one worker. Its paired own-baseline speedup was **2.45×**. At sixteen workers, its paired advantage over the global mutex was **14.38×**. The second ratio reflects both useful parallelism in the striped implementation and degradation of the contended baseline; it is not a 14.38× parallel speedup over one worker.

The global mutex throughput fell substantially when workers were added. All operations, including lookup, must acquire that one mutex, so the workers serialize access while adding synchronization and scheduling costs. Stripes let operations on different owner locks overlap. This explanation follows the code and observed scaling; it is not a measured decomposition of time spent waiting, computing or transferring cache lines.

![Own-baseline scaling](plots/table_scaling.png)

The important negative case is the smallest lookup workload. Striped median throughput rose from **32.61** million attempts/s at one worker to **47.87** at four, then fell to **35.16** at sixteen, about 26.5% below the four-worker peak. Its paired sixteen/one speedup was only **1.01×**. Small insert-only batches also showed essentially no sixteen-worker speedup. The result rules out the claim that more stripes or workers automatically improve this workload.

## Tail latency and hot keys

![Instrumented operation tails](plots/table_tails.png)

At N=100,000 for uniform mixed access, the median trial p99 increased from **261 ns to 56,540 ns** between one and sixteen workers with the global mutex. With stripes, it increased from **220 ns to 1,183 ns**. At sixteen workers the corresponding median timestamp/wrapper p99 baselines were 118 ns and 51 ns. The difference supports a substantial synchronization effect, but instrumentation, scheduling and changed concurrent state are still part of the recorded operation latency. The sampled pass is limited and cannot establish a production service's extreme-tail behavior.

![Hot versus uniform mixed access](plots/hot_keys.png)

Hot keys did not uniformly make the table slower. At one million keys and sixteen workers, striped mixed throughput was **40.13** million attempts/s for hot access versus **29.50** for uniform access. At 100,000 keys it was **46.40** versus **50.33**. A smaller active set can improve locality even while increasing contention. Hot and uniform access also need not have identical hit/success rates or final contents; `success_rates.csv` retains these quantities. I therefore treat this as a combined locality/contention experiment and do not use it to estimate an isolated lock-contention penalty.

## False sharing and true contention

![Counter layout comparison](plots/false_sharing.png)

The counter loop uses lock-free relaxed atomic read-modify-write increments in all three layouts and checks exact final counts. Packed and padded cases give each worker its own counter. Packed counters are eight bytes apart on a 64-byte-aligned base; padded counters are 64 bytes apart. Through eight workers, the packed counters occupy one cache line; at sixteen they occupy two. The shared case has every worker increment one address.

The table below uses million increments/s; the ratio column summarizes paired timing repeats.

| Guest workers | Packed | Padded | Shared address | Paired padded/packed ratio |
|---:|---:|---:|---:|---:|
| 1 | 240.78 | 229.73 | 232.18 | 0.95× |
| 2 | 105.49 | 448.26 | 101.36 | 3.92× |
| 4 | 84.51 | 785.99 | 82.22 | 8.44× |
| 8 | 75.30 | 1148.61 | 80.66 | 14.35× |
| 16 | 121.49 | 1716.65 | 63.47 | 13.26× |

At eight workers, padding's paired advantage was **14.35×**, and at sixteen it was **13.26×**. Conversely, its one-worker ratio was **0.95×**, with all five paired ratios below one in this session. Keeping this control makes clear that padding is not a general single-thread optimization.

The packed/padded comparison is consistent with the cache-coherence cost of repeatedly modifying independent words in a shared line. The shared-address case represents genuine contention on one word, which separating different counters cannot remove. The increase in packed throughput from eight to sixteen workers is not evidence that sharing disappeared: the packed footprint changes from one line to two, and the guest execution resources also change. Without coherence events or verified physical placement, I cannot attribute that change to a single cause or claim measured HITM transfers. The Linux kernel's false-sharing documentation provides the conceptual basis for the layout control [1].

## Coordination, OS evidence and Amdahl's Law

![OS context switches](plots/os_context.png)

OS `getrusage` context-switch deltas are retained per million attempts. The global-mutex cases show more voluntary context switching at higher worker counts, consistent with increased blocking. These measurements also include start/completion coordination; a context switch is not an exact mutex-wait count. They do not replace hardware cycles, cache misses or coherence events.

The short-batch process CPU/wall ratios were unexpectedly low in some cases. Their cause was not isolated. I retain them in the trial/context CSV files as accounting diagnostics and do not convert them to active physical cores, utilization or a CPU-efficiency claim. Wall time is the primary performance measure.

![Separate coordination reference](plots/coordination_context.png)

A separate empty-gate experiment provides context for small batches. For striped uniform lookup at sixteen workers, its median ratio to the mean timed batch was **0.774** at N=10,000, **0.121** at N=100,000 and **0.012** at N=1,000,000. The corresponding median full-batch times were about 284 µs, 1,778 µs and 32,648 µs. One small-N ratio exceeded one in an individual trial because the controls run separately. These are reference ratios, not additive overhead fractions; saying “77.4% of this workload is gate overhead” would be unsupported. No subtraction is made.

![Amdahl context](plots/amdahl_context.png)

For lecture context, I compare paired speedup with

```text
S(p) = 1 / [ f + (1-f)/p ]
f_effective = (p/S(p) - 1) / (p-1)
```

The plotted reference chooses f to match the striped sixteen-worker endpoint; it is not an independent fitted prediction or a directly measured serial fraction. For one-million-key lookup, S(16)=2.45 gives an effective f of about **0.369**. The small-N reference fails to capture the measured rise and subsequent decline, and the global-mutex speedups fall below one. A fixed serial fraction alone cannot explain growing contention, coordination, allocator/cache effects and heterogeneous guest placement. I retain those departures instead of forcing them into an ideal scaling claim.

## Correctness and provenance

The native tests include randomized serial reference checks, forced collisions, private-key sequential references, shared-key balance checks and competing duplicate insert/erase operations. The extended suite uses sixteen guest workers. ASan/UBSan ran the same test scopes successfully; leak checking was explicitly disabled. Python checks cover **56 base and 70 main-seed sequential/trace oracle cases**. The history search accepted **32 base and 20 main bounded histories** while rejecting a deliberately impossible history. The histories respect invocation/response ordering and returns, but are small bounded searches rather than a proof for every schedule.

Main trial validation checks full quiescent key/value snapshots and per-key membership balances from successful inserts/erases. This is stronger than final-size checking, but final-state balances alone do not establish every concurrent find result. The bounded histories and separate stress/reference tests provide additional evidence with stated limits.

The main auditor checks **375 distinct paired trace groups** and independently reconstructs **135 full trace groups** in Python: every smallest-size seed/thread/mode, plus larger first-seed single-worker modes. Other large traces rely on paired fingerprints, frozen source and the seed oracles. They are not represented as fully independently regenerated traces. Source and binary hashes tie the self-test evidence to the collection.

Both main TSan runs stopped during initialization with exit 66 and an unexpected-memory-mapping diagnostic. Standard and extended Helgrind then ran the actual native test scopes, returned zero and reported zero errors from zero contexts. Default system suppressions remain visible in the logs. This is evidence about tested executions, not a guarantee of race freedom [2]. The earlier pilot's successful TSan run remains a separate historical result.

Two failed pre-main launches are also retained. The first coordinator used condition variables and triggered Helgrind's dubious notification checks; a correction moved notification under the mutex, but an extended run still reported condition-variable-library warnings. Revision 3 switched ready/start/done coordination to POSIX semaphores, whose blocking/token semantics are explicit [3]. No custom warning suppressions or error overrides were added. Pilot version-1 timings are not pooled with revision-3 main timings because coordination costs can differ.

The original pilot and main ZIPs remain byte-preserved with outer SHA-256 values. Their inner manifests protect raw files and snapshots. The final analyzer rechecks those bytes, the installed collection source, and the actual race-tool logs before regenerating derived files. No manifest is replaced to accept normalized data. See [README.md](README.md) for commands and [data/processed/a4-main-20261211-204108-972541/validation.json](data/processed/a4-main-20261211-204108-972541/validation.json) for the fresh audit record.

## Lecture and rubric connections

The table demonstrates mutual exclusion, critical sections, safe object lifetime and the importance of protecting the entire shared invariant. Striping connects lock granularity with parallelism and contention. The counter controls connect cache-line granularity and coherence with the difference between false sharing and true sharing. Strong-scaling curves illustrate Amdahl's serial bottleneck while the slowdowns expose overheads outside its simple model. The hot-key and size experiments connect active working set and locality with synchronization. Separate throughput/tail timing, reference checks and unavailable-counter reporting connect to experimental rigor and trustworthy measurement. These are topic-level connections; I do not invent specific lecture slide numbers or quotations.

[RUBRIC.md](RUBRIC.md) maps the six weighted areas—correctness (25), synchronization (25), stress/race/false sharing (20), rigor (20), analysis (25), and report/AI disclosure (15)—to the files. The missing PMU events and failed main TSan initialization are explicit limitations. Helgrind provides the available race-detector evidence; OS statistics are not relabeled as unavailable hardware measurements.

I performed the laptop setup, compilation, experiment launches, reruns and diagnostic capture. OpenAI Codex wrote most code, automated checks, analysis, figures and report prose. Both reference implementations were AI-written. [AI-USE.md](AI-USE.md) gives the full disclosure without attributing undocumented validation authorship or manual calculations to me.

## References

1. Linux kernel documentation, [False Sharing](https://docs.kernel.org/kernel-hacking/false-sharing.html). Conceptual background for independent data sharing a cache line and the need for measurement-based attribution.
2. Valgrind manual, [Helgrind: a thread error detector](https://valgrind.org/docs/manual/hg-manual.html). Tool scope, synchronization modeling and dubious condition-variable notifications.
3. Linux man-pages, [sem_wait(3)](https://man7.org/linux/man-pages/man3/sem_wait.3.html). Semaphore blocking behavior, return values and interruption handling.

All numerical performance findings in this report come from the submitted December 11 laptop main archive. The references support mechanisms and tool semantics, not the measured numbers.

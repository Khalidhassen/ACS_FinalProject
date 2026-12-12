# A3 — Approximate membership filters

**Khalid Hassen · ECSE 4320/6320, Track A · December 7, 2026**

## Question and result

I compared a blocked Bloom filter, a static XOR filter, and a dynamic Cuckoo
filter to measure the tradeoffs among space, false positives, lookup speed,
construction cost, and update behavior. My main study contains **134 conditions
and five predefined input/hash seeds per condition: 670 trials**. A separate
66-trial pilot informed the design. All main trials passed accepted-membership
checks and a fresh audit of 837 raw file hashes, source snapshots, counts,
geometry, placement, and latency samples. A correctness PASS does not imply
that every Cuckoo insertion succeeded.

At one million keys, the 1%-accuracy-goal profile with 90% negative queries gave
XOR the smallest allocation and fastest median bulk lookup. It required more
construction work. Cuckoo supported deletion but suffered a steep insertion
cost near saturation. The Bloom sizing rule missed the 0.1% goal in the pilot
and the retained main diagnostic; a larger allocation met it. The results
therefore support choosing a filter by achieved accuracy and workload, rather
than assuming one implementation always wins.

## Implementations and correctness

| Filter | Representation and operations | Important invariant |
|---|---|---|
| Blocked Bloom | 64-byte aligned, 512-bit blocks; one block per key; odd-step double hashing within it; insert/query | Insertion only sets bits; ordinary deletion is unsupported |
| XOR | Three disjoint index regions; degree-one peeling and reverse fingerprint assignment; approximately 1.30 slots/key; query after static build | Every accepted key satisfies the XOR fingerprint equation; unsuccessful construction cannot be queried |
| Cuckoo | Four packed fingerprints/bucket, two candidate buckets, power-of-two capacity; insert/query/known-present delete | A failed insertion restores the fingerprint payload; deletion requires an exact live-key authorization |

These are project implementations, rather than the papers' optimized libraries.
XOR construction retries at most 32 deterministic seeds. Cuckoo insertion tries
at most 500 relocations, journals each payload mutation, and reverses the journal
on failure. It preserves already accepted keys. All 8/12/16-bit fingerprints are
physically packed; a 12-bit entry can cross a 64-bit word boundary. Cuckoo reserves
zero for empty slots; XOR permits a zero fingerprint.

A subtle deletion error is treating `contains(key)` as proof that the key was
inserted. A nonmember can be a false positive; deleting its matching fingerprint
can remove a live member. I use the benchmark's exact accepted-key ledger to
authorize deletions. Different full keys with the same fingerprint retain
separate multiplicity entries. The unit suite includes an intentional misuse
witness, collision tests, and failed-insertion byte-for-byte payload rollback
checks. Those demonstrate the danger without introducing it into timed runs.

The original native and AddressSanitizer/UndefinedBehaviorSanitizer suites
passed on my laptop, including 8,208,000 packed-value comparisons, 18,000
randomized update steps, and 1,881 failed-insertion payload rollbacks. Python
reconstructed the packed tables and query answers in 42 cases; nine dynamic
cases and thirteen invalid-input cases also passed. The main launch added
24 sizing/wide-seed oracle cases. Both implementations of the checks were
AI-written, so I do not present them as independently human-authored tests.
Leak checking was explicitly disabled; it is not claimed as coverage.

## Environment and measurement

I ran the experiments on my ASUS-TUF laptop with an Intel Core i7-12700H, through
Ubuntu 22.04.3 under WSL2 on Windows. The recorded kernel was
`6.18.58.1-microsoft-standard-WSL2`, G++ was 11.4.0, and Python was 3.10.12. Build
flags were `-std=c++17 -O3 -march=native -Wall -Wextra -Wpedantic`.

The guest exposed CPUs 0–19, approximately 7.6 GiB RAM, and a 24 MiB LLC. I pinned
each benchmark process to **guest CPU 0**; every trial reported affinity `[0]`
and CPU 0. This does not establish physical P/E-core or SMT-sibling placement.
The guest's aggregate cache/topology report is preserved without treating it as
a native physical-core inventory. Neither the process cgroup nor its root had
a finite CPU quota, and recorded throttling counts stayed zero.

I kept the laptop plugged in. Both Windows power snapshots show **Performance**.
Host clock frequency, thermal state, background activity, and hypervisor
scheduling were not fixed or measured. The collection snapshots span
**18:18:36–18:33:35 EST on December 7**, approximately fifteen minutes. Preparation
machine performance is excluded from these results.

| Main-study family | Coverage |
|---|---|
| Accuracy/size/query mix | Three filters × 1M/5M/10M attempted keys × 5%/1%/0.1% goals × 0%/50%/90% negative queries: 81 conditions |
| Fingerprint width | XOR/Cuckoo × three sizes × 8/12/16 bits, 90% negatives: 18 labeled conditions |
| Dynamic occupancy | Cuckoo × 1,048,576/8,388,608 slots × three widths × 50%/75%/90%/95%/97%/98.5% requested initial load: 36 conditions |
| Bloom sizing diagnostic | Original and intermediate sizing inputs at 1M keys: two conditions |

Three Cuckoo controls overlap between the first two families, leaving **134
unique conditions**. Five fixed seeds were declared before main collection;
each repeat uses the same seed across conditions. Sizes within a seed are nested.
The pilot used one fixed seed and two timing repeats, and is kept separate.

Each main trial uses a shuffled pool of 200,000 timing queries, one warm-up pass,
and calibrated repetitions targeting 0.12 seconds of bulk lookup, capped at 512.
Repetitions stay fixed across a condition's five seeds. The pool is reused;
these are warm repeated-query measurements. Case order is shuffled for each
repeat. The 134 calibration processes are excluded from reported performance.

Inserted keys are distinct mixed even preimages of a bijective 64-bit function;
nonmembers use odd preimages. Accuracy and timing negatives use different
ordinal ranges, providing guaranteed disjointness from inserted keys. Accuracy
uses two million nonmembers, increased to five million for widths of at least
12 bits. Positives are drawn from keys actually accepted by the filter.

The plotted center is the median across five seed populations, with min–max
ranges where shown. Each trial also has a 95% Wilson interval for its observed
negative-query FPR. This binomial interval is an approximate query-count model;
it does not capture all hash/input-population variation. I do not pool reused
populations across query mixes and claim extra independent samples.

For space, `BPE = 8 × filter_owned_bytes / accepted_keys`. This includes the
filter object and allocated buffer capacities, including packed padding, but
excludes external input/query/validation vectors, allocator metadata and RSS.
XOR construction scratch is recorded separately. Build time includes filter
allocation/fill and Cuckoo rejection-index bookkeeping; input generation is
outside it.

## Hypotheses recorded before collection

The original `predictions.txt` inside each raw archive preserves the predictions.
After reviewing the pilot, I expected XOR's compact static representation to
trade construction work for query performance; query mix and size to change
locality/branch behavior; and wider fingerprints to improve accuracy while
potentially increasing storage and access cost. I expected high-load Cuckoo
insertion to incur relocations and failures. I also expected timestamp overhead
to complicate tail interpretation. The pilot motivated a larger Bloom allocation,
with the constructor input explicitly separated from the accuracy goal. The main
seeds were declared before collection, rather than selected after seeing results.

## Space versus accuracy

![Space and measured false positives](plots/space_accuracy.png)

For **1M keys, 1% goal, 90% negative timing queries**, the five-seed medians were:

| Filter | Allocated bits/key | Measured FPR | Bulk Mqueries/s | Build seconds |
|---|---:|---:|---:|---:|
| Blocked Bloom | 12.46 | 0.5192% | 43.11 | 0.0136 |
| XOR, 7-bit | 9.10 | 0.7851% | 70.78 | 0.1128 |
| Cuckoo, 10-bit | 20.97 | 0.3725% | 40.89 | 0.0242 |

All three meet the same 1% ceiling, but their achieved FPRs differ. XOR uses
about 27% fewer bits than Bloom here, while accepting more false positives.
That is a space/accuracy tradeoff, not an exact equal-FPR dominance result.

For XOR, approximately 1.30 slots/key gives a payload cost near `1.30 × f` bits/key,
and its measured FPR tracks the `2^-f` heuristic. Cuckoo's approximate accuracy
also depends on occupied candidate slots and its nonzero fingerprint domain.
Power-of-two capacity rounding matters: at the 1% profile, Cuckoo's initial
occupancy was **47.68%** for 1M keys and **59.60%** for 5M/10M keys, despite a
90% sizing hint. It would be misleading to label those lookup tables 90% full.
Their BPEs therefore differ from the separately measured high-load tables.

The 0.1%-goal XOR point estimate slightly exceeded the goal in two distinct
populations: seed-repeat 2 at 1M and 10M keys. These appear as six timing rows
because each population has three query mixes. Their Wilson intervals include
0.1%, so these small differences do not establish a statistically clear
population-FPR violation. They remain visible rather than being rounded away.

## Bloom sizing failure retained

![Original Bloom sizing and larger allocations](plots/bloom_sizing.png)

The pilot's 100k-key Bloom configuration measured **0.176% FPR** for a 0.1%
sizing input. In the main 1M-key diagnostic, the unchanged original rule used
**18.69 BPE** and measured a median **0.16345%**, with a five-seed range of
0.16195%–0.16655%. Every seed's Wilson lower bound exceeded the 0.1% goal.

A constructor input of 0.0001 increased allocation to **24.92 BPE** and measured
**0.0963%**. The predeclared main 0.1%-goal profile used input **0.00001**,
**31.15 BPE**, and measured **0.06115%** at 1M keys; it met the point-estimate goal
in every main seed/size/mix. The input 0.00001 is a sizing control, not a claim
that measured FPR is 0.001%.

Blocking and correlated within-block probes mean a classic global Bloom sizing
formula with a fixed multiplier is not an accuracy guarantee. This experiment
shows the miss and the cost of adding margin. It does not isolate how much comes
from block occupancy versus probe correlation. The intermediate allocation also
met this sample's goal, so the larger main setting is conservative rather than
claimed to be the minimum sufficient allocation.

## Lookup throughput and tails

![Lookup throughput by query mix](plots/lookup_mix.png)

At the 1% goal and 1M keys, Bloom changed from **68.36 Mqueries/s** with all
positives to **43.11** at 90% negatives. XOR stayed near **71** across those mixes.
Bloom's negative queries can exit early, but that did not produce a throughput
advantage here. Its branch-dependent probe loop and mixed outcomes are plausible
contributors; without branch/cache counters, I cannot assign a measured cause.
XOR performs a fixed three-location query. Cuckoo scans candidate fingerprints
and has different early-match behavior. These internals help interpret the
patterns without proving a particular cache-miss rate.

At 10M keys and 90% negatives, the same 1% profiles reached **30.22**, **32.60**,
and **15.38 Mqueries/s** for Bloom, XOR, and Cuckoo. XOR's gap over Bloom narrowed
considerably. Some five-seed timing ranges overlap, especially at larger sizes;
these medians do not establish a universal ranking on other machines or workloads.

![Instrumented lookup tails](plots/lookup_tails.png)

Each trial retained 10,000 timestamped query samples and 10,000 interleaved
clock/wrapper-baseline samples. Quantiles use nearest rank. The figure shows
medians of per-trial p95/p99 values, not a pooled-sample p99. Full raw samples and
all goals' quantiles remain available in the archive and trial CSV.

At 1M keys, 1% goal and 90% negatives, median p95/p99 were **59/67 ns** for Bloom,
**49/103 ns** for XOR, and **53/82 ns** for Cuckoo. Thus the best bulk throughput
did not imply the smallest measured p99 in that slice. Across all main trials,
baseline p99 ranged **15–43 ns**; interruptions also affect tails. I retain these
instrumented values without subtracting one percentile from another. Bulk
ns/query is the lower-overhead throughput measure, while tails provide qualified
per-query timing evidence.

## Size, fingerprint width and build cost

![Size and construction](plots/size_build.png)

XOR's 1%-goal construction median rose from **0.113 s** at 1M to **2.187 s** at
10M, versus Bloom's **0.0136 s → 0.284 s**. All observed XOR builds succeeded
on their first attempt. The maximum recorded XOR auxiliary construction storage
was **350.95 MiB**, separate from its compact query-time table and external keys.

At 10M keys, the 1%-goal tables occupied about **14.85 MiB** for Bloom,
**10.85 MiB** for XOR, and **20.00 MiB** for Cuckoo. They remain below the guest's
24 MiB LLC individually, yet query/key buffers, shared host activity, hashing,
and packed accesses also matter. I do not interpret slowdown as proof of a
specific LLC capacity crossing or a measured DRAM bottleneck.

An additive model divides XOR's extra construction time by its median lookup
saving over Bloom. At the 1% goal and 90% negatives, the modeled amortization
counts are about **10.95M queries at 1M keys**, **81.42M at 5M**, and **788.35M at
10M**. These are estimates using warm-kernel medians and unequal achieved FPRs,
not directly measured end-to-end break-even points. A short-lived set may not
recover XOR's construction cost.

![Fingerprint effects](plots/fingerprints.png)

At 10M keys, XOR's 8/12/16-bit median FPRs were **0.3937% / 0.0242% / 0.00148%**;
lookup throughput was **43.20 / 23.63 / 22.06 Mqueries/s**. Cuckoo's corresponding
FPRs were **1.8516% / 0.11558% / 0.0070%**, with **23.66 / 15.43 / 17.34 Mqueries/s**.
Wider fingerprints improve accuracy, but speed is not strictly monotonic:
16-bit Cuckoo had a higher median than 12-bit here. Their timing ranges overlap.
Cheaper aligned packed accesses are a hypothesis for that ordering, not an
isolated causal measurement.

## Dynamic occupancy and insertion failure

![Insertion and deletion throughput](plots/dynamic_updates.png)

![Failures, relocation pressure and actual load](plots/dynamic_failures.png)

Fixed-capacity tables make the occupancy sweep distinct from rounded lookup
sizing. At each initial requested load, a new-key insertion batch raises
occupancy, then a known-present deletion batch lowers it. The batch is 1% of
capacity, capped at 20,000 operations: **10,485** attempts for the smaller table
and **20,000** for the larger. Throughput is therefore reported with exact actual
start/end loads; these are not identical constant-load intervals across capacities.

For the **1,048,576-slot, 12-bit** table:

| Requested initial load | Actual initial load | Insert attempts M/s | Successful inserts M/s | Pressure failures | Mean relocations/attempt | Delete M/s |
|---|---:|---:|---:|---:|---:|---:|
| 50% | 50.00% | 26.64 | 26.64 | 0% | 0.034 | 112.11 |
| 90% | 90.00% | 7.25 | 7.25 | 0% | 5.40 | 49.38 |
| 95% | 95.00% | 1.44 | 1.44 | 0% median | 34.03 | 36.45 |
| 97% | 96.99% | 0.209 | 0.155 | 25.78% | 239.24 | 35.95 |
| 98.5% | 97.91% | 0.113 | 0.0230 | 79.79% | 422.06 | 35.80 |

These columns are separate medians, so their ratios need not reproduce another
column's median exactly. At 98.5% requested load, initial filling itself rejected
a median **6,136 keys**. The table did not achieve the requested initial load.
The subsequent pressure batch paid for long eviction walks and 500-step failed
paths; rollback preserves correctness but cannot make that work free.
Relocation counts count forward kicks; undo writes add time but are not counted
a second time as relocations.

The larger 12-bit table at 98.5% requested load similarly reached about **97.91%**
initial occupancy, rejected a median **49,310** initial insertions, and rejected
**75.03%** of the new pressure batch. These are properties of this bounded
implementation and workload, not a universal maximum occupancy for all Cuckoo
filters. Deletion avoids eviction walks and remains much faster near saturation,
although its batches are short, and favorable temporal locality from verification
is a limitation. Lookup-before-update and post-phase verification are outside
update timers. All remaining accepted keys were checked after both update phases.

## Connections to lecture concepts and practical choice

This work connects to compact representations and probabilistic hashing through
the BPE/FPR curve, to cache locality through blocked versus scattered probes,
and to control-flow costs through outcome-dependent lookup loops. Construction
amortization explains why a static filter's query advantage may require a long
lifetime. Cuckoo's relocation growth illustrates how occupancy and collision
resolution affect algorithmic work beyond asymptotic lookup complexity. Its
rollback and exact deletion precondition connect API invariants to correctness.
These are topic connections; I do not claim specific lecture-slide citations
without the slides.

For a repeatedly queried static set, I would consider XOR when its construction
and temporary memory can be amortized. For insertion-only use, blocked Bloom
has simple updates, but its sizing must be validated at the required accuracy.
For insert/delete use, Cuckoo is appropriate with an exact membership contract
for deletion and occupancy headroom; the observed 97%–98.5% requested-load region
is a poor choice for sustained insertion in this implementation. Read-only thread
scaling is conditional in the handout on implementing concurrency; this project
implements a single-thread API. Hardware cache/branch counters were not collected,
so architectural causes remain qualified rather than asserted as measured events.

## Reproduction and sources

`README.md` provides the build, collection and analysis commands. The submission
contains code, original pilot/main ZIP bytes, archive SHA-256 records, processed
CSV/JSON, eight PNG/SVG figures, validators and an AI-use disclosure. Analysis
revalidates both archives before regenerating derived files. Raw manifests are
preserved; failed insertions and goal misses remain in the tables.

Algorithm background: Graf and Lemire, [XOR filters](https://arxiv.org/abs/1912.08258),
and Fan et al., [Cuckoo filters](https://pdl.cmu.edu/ftp/FS/cuckoo-conext2014.pdf).
These explain the static fingerprint and bucketized dynamic approaches; all
reported numbers here come from my archived laptop runs. The assignment scope
and rubric come from the supplied ECSE 4320/6320 Track A handout, A3, page 4.
`AI-USE.md` distinguishes my execution/data-collection work from AI-written
implementation, tests, analysis and report prose.

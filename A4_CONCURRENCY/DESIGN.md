# A4 design and pre-collection plan

**Historical starter plan:** the laptop pilot is complete. MAIN_STUDY.md records
the next concrete design; the original planning notes below remain for context.

## Structure and invariants

The selected indexed structure is a fixed-directory, bucketized hash table for
64-bit integer keys and 64-bit values. Insert means insert-if-absent: a duplicate
returns false and preserves the old value. Find returns a copied value and a
presence bit. Erase returns whether a key was present and removed.

Both coarse and striped variants use the identical bucket-vector code. The
owner lock of bucket b is `locks[b & (lock_count - 1)]`; the coarse baseline has
one lock and the second strategy has 64. Counts are powers of two and every
bucket has exactly one owner. Every operation holds that mutex while inspecting
or changing any part of its bucket. No operation holds two table locks, so there
is no table lock-order cycle. No callback, user reference or pointer survives
unlock. There are no lock-free reads of resizable vectors and no concurrent
outer-directory rehash.

Vector growth and erase are protected by the owner mutex. An exception unwinds
through RAII and releases the lock. There is no unsynchronized mutable global
size counter; final size is computed from a quiescent snapshot after join.
Snapshot checks bucket ownership and duplicate keys and compares full key/value
state. Destruction and inspection occur only after all workers finish. Launch
failures cancel and join already created workers, rather than leaving joinable
threads or workers blocked behind an unopened start gate.

An easy AI-generated bug would be locking writes while leaving finds unlocked,
because a reader can then race with vector reallocation/erase. Another would be
updating an ordinary shared `size` member while holding unrelated stripe locks.
Cache coherence does not make either C++ data race valid. The implementation
avoids both designs, and race/stress/history checks test the resulting contract.

## Pilot coverage

With at least eight allowed guest CPUs:

| Family | Conditions |
|---|---:|
| Two strategies × four uniform workloads × 1/2/4/8 workers, N=100,000 | 32 |
| Two strategies × hot mixed workload × 1/8 workers | 4 |
| Packed/padded/shared atomic counters × 1/2/4/8 workers | 12 |
| Total | 48 |

Each has two timing repeats at fixed seed 4320; calibrations are separate.
These are timing repetitions, not independent input populations. Main collection
will use predeclared additional seeds. Thread placement uses the first T allowed
guest CPUs with one worker pinned to each; it makes no native physical P/E/SMT
claim. Guest topology, cache-line metadata, cgroup limits, power and tools are
saved for later interpretation. Fixed affinity is a control, not proof that
frequency, host scheduling or physical-core resources are fixed.

## Trace and final-state checks

N is the logical key universe and the total operation count per round. Lookup
starts with N keys and queries a disjoint 2N domain at roughly 50% misses. Insert
starts empty and inserts N distinct keys exactly once. Update/mixed start with
N/2 keys and use exact operation-type fractions. A shuffled global trace is
partitioned round-robin among workers, avoiding systematic operation-type bias
from assigning unshuffled periodic types to worker IDs. Both locking strategies
receive identical traces. Independent Python generation validates fingerprints
of the complete trace, not only a workload label.

Shared updates' final reference is initial membership plus each successful
insert minus each successful erase, separately for every key. Each net state
must be zero or one, and the full sorted key/value snapshot must match. This
is stronger than a final-size-only check, but does not prove that every
concurrent return was linearizable. Private-key stress checks returns against
per-worker sequential maps; competing duplicate operations have known exact
success totals; small shared histories are checked for a real-time-compatible
sequential order. The Python checker preserves completed-before-invoked edges
and verifies find presence/value and insert/erase returns against the reference.
It rejects an impossible duplicate-success history as a sanity test of itself.

The common value function is deterministic for benchmark keys, so successful
reads can be checked inside the worker without sharing a reference map. Serial
and private-key stress also use varied inserted values to test duplicate-value
preservation and avoid relying only on the benchmark's fixed-value pattern.

## Timing boundaries and pitfalls

Batch timing includes release/notification coordination and per-operation trace
traversal, locking, data-structure work, result flags and thread-local statistics.
Thread construction, affinity, ready wait, table reset/prefill and correctness
checking are excluded. Fresh insertion grows inner vectors inside the timer, so
allocator cost remains part of the insert API. Fresh rounds are not an
allocation-free steady-state model. One empty-gate control and round timings
remain visible without subtraction.

Instrumented latency is measured in a separate fresh-table pass, sampled across
worker traces. Quantiles include mutex wait and timestamps; per-worker samples
are combined to represent that sampled operation mix. Samples are not a full
arrival-process latency distribution. Bulk throughput is not polluted by those
per-operation timestamps. Baseline percentiles are never subtracted from latency
percentiles. This prevents fabricated negative values and invalid percentile
arithmetic.

Counter experiments use actual relaxed atomic read-modify-write instructions;
a plain local increment might be optimized away and would change the question.
Packed/padded layouts use independent logical counters, while the shared layout
is a true-contention control. Address offsets and exact totals are checked.
The 64-byte assumption must be reported with guest cache metadata, and timing
alone cannot identify a physical coherence event or prove native placement.

## Hypotheses and main-stage plan

1. Lock striping may improve uniform concurrent access, while one-worker,
   allocator-heavy, small-batch or hot-key cases may gain little or lose.
2. Packed counters may scale worse than padded counters on workers that contend
   for a line. Padding cannot remove true sharing; one-worker differences should
   not be presented as proof of inter-core coherence traffic.
3. Tail latency may grow with contention and host interruptions; report raw
   p95/p99 with baseline context and min/max repeat spread.
4. Strong scaling will depart from a simple ideal curve when coordination,
   allocator work and lock contention grow. Do not hide losses or force a fit.

After reviewing the pilot, collect approximately 10k/100k/1M universes, up to
16 workers on the 20-vCPU guest, all required workloads, both strategies, five
predeclared seed/timing repeats, hot controls and atomic layouts. Add scoped PMU
collection if the capability probe succeeds; otherwise preserve its diagnostic
and report OS statistics without asserting cache/coherence counter values.

Planned plots: strategy throughput and speedup versus workers; size/workload
comparisons; instrumented tails and context switches versus workers; hot-key
contention; packed/padded/shared atomic throughput and padding ratios. Connect
results to mutual exclusion, contention, cache-line ownership and Amdahl's Law.
For fixed-total-work scaling use `S(T)=throughput(T)/throughput(1)`. An inferred
serial fraction is a model, not a measured lock fraction: growing overhead,
heterogeneous guest execution or superlinear behavior can invalidate a simple
fit. Do not clip such cases into a misleading physical interpretation.

The final report must include one measured negative case, original hypotheses,
methodological limits and the honest AI-use division. This starter is not the
final size/thread sweep or report.

## Background references

- [Linux kernel documentation: False Sharing](https://docs.kernel.org/kernel-hacking/false-sharing.html)
  explains the cache-line sharing mechanism, layout pitfalls and coherence-tool context.
- [GCC instrumentation options](https://gcc.gnu.org/onlinedocs/gcc/Instrumentation-Options.html)
  documents AddressSanitizer, UndefinedBehaviorSanitizer and ThreadSanitizer.
- [Linux perf security documentation](https://www.kernel.org/doc/html/latest/admin-guide/perf-security.html)
  explains why hardware-event availability and permissions must be checked.

The code and automated checks in this package were AI-written for this project;
no performance numbers from those sources are substituted for laptop runs.

# A3 experiment plan

**Historical plan:** The pilot and full study are now complete. MAIN_STUDY.md records the concrete main design; REPORT.md presents the actual results. The planning language below is retained as historical context.

## Pilot: 33 conditions, two repeats

| Family | Conditions | Scope |
|---|---:|---|
| Size and negative share | 18 | Three filters × 100k/1M keys × 0%/50%/90% negative timing queries, 1% target profile |
| Accuracy profiles | 6 | Three filters × 5%/0.1% target profiles, 100k keys, 90% negative timing queries |
| Dynamic occupancy | 9 | Cuckoo 8/12/16 bits × 50%/90%/97% requested initial load in a fixed 262,144-slot table |

Each normal pilot condition uses 100,000 timing queries, 200,000 separate known
negatives for FPR, and 5,000 timestamped latency samples plus 5,000 timing-baseline
samples. Repetitions calibrate toward 0.08 seconds of bulk lookup and remain
fixed across the condition's two repeats. Build, verification and dynamic
updates are outside that lookup timer and can dominate total process runtime.

Seed 4320 is fixed for the pilot. This permits exact repeated-state checks, but
the two repeats are timing repeats, not independent random-filter populations.
The nominal dynamic-profile FPR parameter is 8/(2^fingerprint_bits−1); it is
not a hard bound imposed on the measured FPR. Achieved load is recorded and
can fall below requested load if insertion fails.

## Main collection after review

The required work will cover the following, scaled to the recorded WSL memory:

1. **Space versus accuracy:** actual filter-owned/payload bits per accepted key
   versus measured FPR, including requested 5%, 1%, 0.1% profiles. Measured
   accuracy must determine the comparison because widths and table rounding
   create discrete, unequal achieved FPRs.
2. **Working-set sizes:** approximately 1M, 5M and 10M inserted keys where the
   pilot's memory/build costs make this practical. Report both attempted and
   actually accepted set sizes. XOR build scratch counts separately.
3. **Lookup throughput and tails:** 0%, 50% and 90% negative shares; bulk
   throughput plus raw instrumented p50/p95/p99 and the clock/wrapper baseline.
4. **Fingerprints:** 8, 12 and 16 bits for XOR and Cuckoo, with physically packed
   allocation measurements. Increase independent-negative counts for rare FPRs.
5. **Dynamic updates:** fixed-capacity Cuckoo tables at moderate through very high
   achieved occupancy, with insert attempts/successes/failures, evictions and
   known-live deletion throughput. Retain failures and actual load intervals.
6. **Replications:** five timed repeats per main condition, with seed policy
   explicitly declared before collection. Avoid counting calibration as data.
7. **Pitfall/negative case:** retain a measured or demonstrated failure such as
   high-load rejection, collision-sensitive deletion misuse, or timestamp
   overhead dominating the interpretation of a short lookup.

The main source/design will record predictions before its collection. It may
be adapted using the pilot; that sequence will be disclosed. No performance
ordering among filters is assumed as a result in advance. Read-only thread
scaling is conditional in the handout and is outside this single-thread API.

## Planned figures

- Allocated bits per accepted key versus achieved FPR, with finite-sample
  uncertainty and no zero-FPR claims.
- Lookup throughput versus negative share and set size.
- Instrumented p95/p99 versus negative share, with baseline context.
- Cuckoo insertion/deletion throughput versus achieved occupancy.
- Insertion failure rate and relocation statistics versus occupancy.
- Fingerprint width / space / accuracy tradeoffs, with construction costs and
  static-versus-dynamic interpretation in the report.

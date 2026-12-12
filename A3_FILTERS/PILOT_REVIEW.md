# A3 laptop pilot review

**Historical pilot review:** The larger study described below has now been completed. See REPORT.md for the five-seed main results; pilot timings remain separate.

Original data: `data/raw/a3-pilot-20261207-165814-597076.zip`.
All 66 trials and 125 raw file hashes passed fresh validation. Source snapshots,
exact trial coverage, raw percentiles, placements and numerical identities
passed. Both Windows power snapshots show Performance mode. The recorded
process cgroup and root have no finite CPU quota. The native and sanitized
correctness checks also passed; leak checking was disabled explicitly.

The collection power snapshots span approximately 16:58:15–16:58:27 EST on
December 7. The two pilot repeats are preliminary, not final five-seed results.

For the 1M-key, 1%-goal profile with 90% negative timing queries:

| Filter | Allocated bits / accepted key | Observed FPR | Median Mqueries/s |
|---|---:|---:|---:|
| Blocked Bloom | 12.46 | 0.5405% | 41.94 |
| XOR, 7-bit | 9.10 | 0.7785% | 69.92 |
| Cuckoo, 10-bit | 20.97 | 0.3795% | 35.63 |

These profiles have different achieved accuracy. The table is not an exact
equal-FPR comparison. Cuckoo's power-of-two rounding lowers its actual load and
raises bits/key; comparing only the nominal requested accuracy would hide that.

The 100k-key Bloom 0.1%-target setting observed **0.176% FPR**, a goal miss.
The original setting is retained. The main study will test larger allocation
through the existing constructor, with sizing input and accuracy goal labeled
separately, and measure achieved accuracy for five declared seeds.

At 97% requested initial load in 262,144 Cuckoo slots, initial construction
rejected some insertions. The subsequent 2,621-attempt pressure batch rejected
775/779/778 keys for 8/12/16-bit fingerprints, respectively. Mean relocations per
attempt were about 255–258, including failed attempts' 500-step rollback paths.
All accepted keys remained present through pressure/deletion checks. A PASS is
accepted-set correctness, not a claim that these attempted builds were complete.

Instrumented p99 values and the clock/wrapper baseline varied across runs. The
main study will keep raw samples, increase sample counts and avoid treating
percentile differences as exact isolated lookup latency. No baseline subtraction
or fabricated negative timing is used.

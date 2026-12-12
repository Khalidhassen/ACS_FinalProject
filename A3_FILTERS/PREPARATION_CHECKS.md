# Starter preparation checks

**Historical preparation record:** These assistant-machine checks preceded the pilot. My laptop pilot and main studies are now complete and are documented separately in REPORT.md.

The assistant completed these software checks before delivering the starter:

- GCC build with warnings enabled.
- 42 separate Python table/hash-oracle cases, nine dynamic cases and thirteen
  invalid-input rejections.
- Native and address/undefined-behavior sanitizer runs: 8,208,000 packed-value
  reference comparisons, 18,000 randomized Cuckoo update steps and 1,881
  failed-insertion payload rollbacks, plus XOR bounds/static-API checks.
- A collision-multiplicity check and an intentional absent-false-positive
  deletion misuse witness. The real benchmark uses an exact authorization ledger.
- Complete 33-condition, 66-trial pilot through the collection and audit path.
- Recomputed raw latency percentiles, count/rate identities and query-FPR bounds.
- Auditor rejection of byte-modified raw JSON and missing trial coverage.
- A zero-FP count retained a positive statistical upper bound.

AddressSanitizer and UndefinedBehaviorSanitizer passed. LeakSanitizer cannot run
in this supervised preparation environment and is disabled explicitly in the
test configuration. No claim of leak-check coverage is made.

The assistant's generated benchmark results and executables are excluded from
this starter ZIP. They are not laptop performance results. My original A3 data
will come from running the provided pilot on my own laptop.

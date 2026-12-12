> Historical preparation evidence. These checks are not the final laptop main-session measurements; see REPORT.md and the main raw archive.

# A4 starter preparation checks

**Historical revision-1 record.** See HELGRIND_FIX.md and FIX_CHECKS.md for the
subsequent coordinator revision.

The assistant ran these checks on the preparation machine (GCC 14.2,
Python 3.12). They are software checks, not my ASUS laptop performance data.

- Warning-enabled C++17 release, native, ASan/UBSan and TSan builds passed.
- Ten serial reference cases with 20,000 random operations each, ten forced
  collision cases, ten private-key concurrent reference cases and ten shared-key
  concurrent per-key-state cases passed. Stress used four pinned guest workers
  and 4,000 operations per worker per case.
- Two competing duplicate-insert/delete cases enforced exact success counts.
- Native, ASan/UBSan and TSan runs passed the same test scope. Leak checking was
  explicitly disabled; no leak-check coverage is claimed.
- 56 separate Python trace/sequential-oracle cases passed at boundary seeds
  zero and UINT64_MAX for both locking strategies and all workload modes.
- 32 bounded concurrent histories had a legal real-time-compatible sequential
  explanation. Seven of these preparation histories contained cross-worker
  invocation-interval overlap. The checker rejected a deliberately impossible
  duplicate-success history. This is bounded evidence, not a formal proof.
- Nine packed/padded/shared counter cases had exact totals and verified actual
  address spacing. Thirteen malformed-input cases were rejected.
- The complete 48-condition, 96-trial pilot collection/audit path passed with
  181 hashed raw files. The validator reconstructed complete trace fingerprints
  independently and checked raw quantiles and operation identities.
- Altering a raw JSON byte was rejected. Removing a trial, even after removing
  its manifest entry, was rejected by exact coverage checks.
- One-million-key, eight-worker fresh-insert and mixed table cases passed
  full-state/count checks at the planned maximum main-study universe size.
- PMU capability was unavailable on the preparation machine and was not
  represented as a successful table or coherence-counter measurement.

Preparation executables, raw timing data and derived performance summaries are
excluded from the starter ZIP. My laptop must run the supplied launcher to
produce its own environment, race-tool capability and pilot measurements.

# Main-study preparation checks

**Historical preparation record:** These checks preceded the completed laptop main collection. The pending-status language below refers to that preparation stage; see REPORT.md for final results.

These checks were run by the assistant on the preparation machine. They are
software checks, not performance measurements from my ASUS laptop.

- Original C++ sources and pilot build/test/collection/validation scripts remain
  byte-identical to the pilot version.
- Original native and address/undefined-behavior sanitizer checks passed,
  including 18,000 update steps and 1,881 rejected-insertion payload rollbacks.
- The original Python checks passed, plus 24 main-profile/wide-seed table-oracle
  checks. Both reference implementations and the validators are AI-written.
- The main design contains 134 unique conditions and five predefined seeds,
  producing 670 main trials plus excluded calibrations.
- The complete launcher/collector/auditor path passed a 13-condition, 26-trial
  smoke study with two seed populations and 72 hashed raw files.
- Changing a raw JSON byte was rejected. Removing a trial, even after removing
  its manifest entry, was rejected by exact coverage validation.
- A 10,000,000-key, 16-bit XOR build passed accepted-membership and geometry
  checks. Recorded construction scratch was 368,000,512 bytes.
- An 8,388,608-slot Cuckoo table at 98.5% requested load passed accepted-set
  checks while retaining both initial and pressure insertion failures.
- Leak checking is disabled explicitly; no leak-check coverage is claimed.

Generated preparation measurements, executable binaries and smoke results are
excluded from this package. The original laptop pilot ZIP is included unchanged
with its audited derived CSV tables. The full laptop study is still pending.

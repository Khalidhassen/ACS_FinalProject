> Historical preparation evidence. These checks are not the final laptop main-session measurements; see REPORT.md and the main raw archive.

# A4 main-stage preparation checks

**Historical revision-1 record.** See HELGRIND_FIX.md and FIX_CHECKS.md for the
subsequent coordinator revision.

These are assistant-machine software checks, not my ASUS laptop measurements.

- The original pilot C++ and original five build/run/test/collection/validator
  scripts remain byte-identical to the laptop pilot snapshot.
- The original native/ASan+UBSan/TSan checks passed again.
- Extended native, ASan+UBSan and TSan shared/private/duplicate-operation stress
  passed at nine pinned guest workers, the preparation machine's available
  count. On the laptop the same tests select up to sixteen allowed workers.
- Seventy additional main-seed Python sequential/trace oracles and twenty
  additional bounded histories passed. Bounded histories are not a proof for
  arbitrary concurrent schedules. Both oracle and implementation are AI-written.
- The full launcher/collector/auditor path passed a 46-condition, 92-trial smoke
  study with two declared seeds and 188 hashed raw files.
- Tampering with a raw byte and removing a trial despite adjusting its manifest
  entry were both rejected by the main auditor.
- The original 96-trial laptop pilot remains valid from the new source tree.
- The twenty-CPU main design has 165 unique conditions and five predefined
  repeats, totaling 825 trials. Table seeds vary; atomic counters have no
  randomized input and use timing repetitions.
- Leak checking is explicitly disabled and is not claimed.

Preparation binaries, smoke timings and performance summaries are excluded from
this main-study package. The laptop main collection, plots and final report
remain pending. Original laptop pilot ZIP bytes and derived audit tables are
included without modifying their manifests.

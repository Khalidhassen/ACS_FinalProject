# Revision-2 preparation checks

The assistant tested the revised coordinator on the preparation machine:

- Native and ASan/UBSan original reference/stress checks passed.
- Original and extended ThreadSanitizer checks passed, with nine available
  guest workers for extended stress. The laptop will select up to sixteen.
- All 56 original and 70 main-seed Python oracles, 32 original and 20 main-seed
  bounded histories passed.
- Extra ASan/UBSan checks exercised a throwing worker, a failed affinity setup,
  clean joining, and a healthy launch after those failures.
- The complete main collector/auditor smoke path passed 46 conditions and
  92 trials with two seeds, using coordinator revision 2.
- The original 96-trial pilot was freshly audited against its original source
  snapshot with unchanged ZIP and manifest bytes.
- Source inspection confirms the two previously unlocked notification sites
  now notify while holding the predicate mutex; joins remain outside it.

Helgrind is not installed on the preparation machine. No revision-2 Helgrind
pass is claimed here. The laptop launcher will run its actual race checks again,
including the existing strict Helgrind fallback if TSan cannot initialize.
No suppression, warning filtering or success override was added.

These are software checks, not laptop performance results. Leak checking remains
explicitly disabled. Preparation binaries and smoke timing data are excluded
from this package. Pilot version 1 and main coordinator revision 2 must not be
pooled as though they had identical timing infrastructure.

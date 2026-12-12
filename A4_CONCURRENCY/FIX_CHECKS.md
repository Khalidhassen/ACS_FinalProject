> Historical preparation evidence. These checks are not the final laptop main-session measurements; see REPORT.md and the main raw archive.

# Revision-3 preparation checks

The assistant tested the POSIX semaphore coordinator on the preparation machine:

- Original native and ASan/UBSan reference/stress checks passed.
- Original and extended ThreadSanitizer checks passed. Extended stress used nine
  available guest workers here; the laptop selects up to sixteen.
- The 56 original and 70 main-seed Python oracles passed, along with 32 original
  and 20 main-seed bounded histories.
- Extra ASan/UBSan checks exercised a throwing worker, failed affinity setup,
  clean joins, and 100 subsequent healthy semaphore launches with exact counts.
- The complete main launcher/collector/auditor smoke path passed 46 conditions
  and 92 trials with two seeds, using coordinator revision 3.
- The original 96-trial pilot still passes its audit against original archived
  sources and unchanged ZIP/manifest bytes.
- Active runtime source has no condition-variable use. POSIX ready/start/done
  semaphore operations replace the old condition-variable coordination path.
- Table and benchmark operation source files remain byte-identical to version 1.

Helgrind is not installed here. A revision-3 Helgrind pass is not claimed from
these preparation checks. The laptop launcher must run its actual race checks;
strict error-exit and zero-error requirements remain active with no suppression.
Leak checking remains explicitly disabled. Preparation performance data and
executables are excluded from this package.

The latest uploaded laptop output established PASS_HELGRIND for the standard
revision-2 suite, followed by three glibc condition-variable reports in extended
checks. The first fix therefore did not fully resolve the compatibility issue.
Both prior versions and diagnostics are preserved. There are no completed main
measurements to reuse or relabel; main collection must run with revision 3.

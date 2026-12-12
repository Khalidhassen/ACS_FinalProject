# Final package checks

The final analysis was freshly run against the preserved laptop archives with `python -B scripts/analyze_a4.py` after the report and figure workflow was prepared.

| Check | Result |
|---|---|
| Main audit | PASS: 165 conditions, 825 trials, 1,045 raw-file hashes |
| Installed collection source versus original snapshots | PASS |
| Main and pilot original outer ZIP SHA-256 values | PASS |
| Original pilot audit using its own archived version-1 source | PASS; kept separate from main |
| Standard and extended main Helgrind records | Exit 0; zero errors from zero contexts; logged test scopes match native tests; default suppressions retained |
| Main TSan limitation | Initialization failure recorded, exit 66; no main TSan pass claimed |
| PMU limitation | Unavailable capability probe; no measured-zero event or scoped table-counter claim |
| Original failed-launch diagnostic hashes | PASS |
| Trial and summary row coverage | 825 and 165 respectively |
| Generated figures | Eight PNGs, visually reviewed |
| Relative Markdown links | Resolved to included files |
| Python and shell syntax | PASS |
| Changed-byte negative test | A deliberately changed main ZIP was rejected with original-archive hash mismatch |

The detailed fresh record is `data/processed/a4-main-20261211-204108-972541/validation.json`; it includes the analysis-script digest and both original archive audit results. Validation was performed on recorded laptop results; no new preparation-machine performance measurement was substituted.

This package contains source, reproducible analysis, raw evidence, derived tables, plots and documentation. It excludes executables, virtual environments and Python caches. It has not been uploaded or committed to GitHub by the assistant.

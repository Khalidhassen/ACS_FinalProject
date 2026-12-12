# A4 — Concurrent indexing, lock contention and false sharing

I compared a mutex-protected hash table with a 64-stripe version on my ASUS laptop. I also measured packed and padded independent atomic counters, with a shared-address counter as a true-contention control. The final study contains **165 conditions and 825 trials**, all accepted by the byte, source, correctness and coverage audit.

The report is [REPORT.md](REPORT.md). It includes the implementation, methods, all eight figures, negative results, lecture connections and measurement limits. [RUBRIC.md](RUBRIC.md) maps the project requirements to concrete evidence; [AI-USE.md](AI-USE.md) explains my work and the AI assistance.

## Main findings

- Lock striping substantially improved throughput over the global mutex with multiple workers, especially for larger tables. That relative advantage is different from parallel speedup over the striped implementation's own one-worker baseline.
- More workers did not always help. At 10,000 keys, striped lookup throughput peaked at four workers and fell at sixteen. Small fresh batches are sensitive to synchronization and coordination costs.
- Padding independent atomic counters greatly improved throughput with multiple workers. The shared-address control remained contended. One-worker padding was not a consistent advantage.
- Concentrating accesses on hot keys changed locality, hit rates and contention together; it did not uniformly reduce throughput.
- Main-session native and ASan/UBSan checks passed. Both standard and extended Helgrind suites reported zero errors with default suppressions. TSan built but could not initialize in the main session. Hardware PMU events were unavailable; no hardware cycles or coherence counts are invented.

## Recreate the submitted analysis and plots

Use Ubuntu/WSL and Python 3.10 or later. Run these commands **in WSL**, from the extracted project folder:

```bash
cd ~/track-a/A4_CONCURRENCY
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -B scripts/analyze_a4.py
```

If `venv` support is missing, install Ubuntu's `python3-venv` package first. The analysis uses Matplotlib plus the Python standard library. It does not require a compiler, administrator access, perf or a new hardware run. It checks the original pilot with the pilot's own archived source, audits the main ZIP against the installed revision-3 source, then regenerates `data/processed/a4-main-20261211-204108-972541/` and `plots/`. A mismatch fails validation. The original raw archives are never rewritten.

The command can take a few minutes because it also reconstructs selected full traces in Python. The submitted main session should report **PASS, 165 conditions, 825 trials, 1,045 raw files hashed**. The ZIP itself also has an outer SHA-256 recorded in `data/raw/archive_sha256.json`. Keep the original ZIPs; do not replace their manifest hashes after changing data. The `.gitattributes` file disables text normalization for `data/raw/`.

## Rebuild and collect a new study

This step is optional for reviewing the submitted results. It requires Linux/WSL, g++ with C++17, pthreads, Python 3, and Valgrind for the Helgrind fallback when TSan cannot initialize. Install system packages through the usual Ubuntu package manager if needed. Keep the laptop plugged in, select Performance in Windows, and close unnecessary heavy applications.

```bash
cd ~/track-a/A4_CONCURRENCY
bash scripts/run_main_a4.sh
```

The launcher builds release and sanitizer executables, runs the standard and extended tests, calibrates work amounts, and collects a new uniquely named raw session plus ZIP. It stops on detected races or unexplained failures. My main session took about 15 minutes between its before/after power snapshots; another machine or host load can take longer.

A new session must be reviewed separately. The submitted analyzer intentionally accepts only named archives in the preserved archive manifest; do not overwrite the submitted session or alter its recorded hashes to accept a new run. A newly collected raw directory can be audited with the original auditor:

```bash
python3 -B scripts/validate_main_a4.py data/raw/a4-main-NEW-SESSION
```

That command creates a fresh processed directory, so its output path must not already exist. It checks installed source hashes against the source used for that session. Keep results from different coordinator revisions separate.

## Repository contents

| Path | Purpose |
|---|---|
| `src/` | Table, benchmark, PMU capability probe and native stress tests |
| `scripts/` | Build, collection, reference/history checks, raw auditors and final analysis |
| `data/raw/*.zip` | Original pilot and main archives, including source snapshots, tests, raw trials and byte manifests |
| `data/raw/diagnostics/` | Original failed pre-main race-tool outputs with hashes |
| `data/processed/` | Audited trial/summary tables, paired speedups, success rates, model references and validation records |
| `plots/` | Eight regenerated PNG figures linked in the report |
| `legacy/` | Original pilot and revision-2 coordinator source and provenance |
| `DESIGN.md`, `MAIN_STUDY.md` | Implementation/design and study specifications |
| `PILOT_REVIEW.md`, `HELGRIND_FIX.md`, `*_CHECKS.md` | Historical pilot, corrections and preparation evidence; separate from main results |
| `REPORT.md`, `RUBRIC.md`, `AI-USE.md` | Final interpretation, requirement mapping and authorship disclosure |
| `requirements.txt` | Plotting dependency for reproducibility |

Upload this extracted **A4_CONCURRENCY folder and its contents** to the GitHub submission repository. Generated executables, `.venv` and Python caches are excluded. The raw measurement ZIPs are intentional research evidence and should remain committed as ZIPs. GitHub can display the Markdown report and PNG plots directly.

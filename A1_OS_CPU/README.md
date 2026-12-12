# A1: CPU Affinity, CPU Quotas, and Their Interaction

**Khalid Hassen · ECSE 4320/6320 · December 6, 2026**

I studied two Linux scheduling controls on my Windows/WSL laptop: CPU affinity and cgroup CPU-time quotas. The experiment contains 90 main trials across 18 conditions, with five repeats each, plus a separate four-condition pilot and calibration records.

**Read [REPORT.md](REPORT.md)** for methods, results, interaction analysis, and limitations. [AI-USE.md](AI-USE.md) explains contributions and validation provenance. Hypotheses recorded before each collection are preserved inside the raw session ZIPs.

The main finding is that widening the allowed guest CPU set improves four-worker throughput when the CPU-time budget permits it. At a 100% quota, allowing four CPUs produces nearly the same throughput as allowing one. A single worker also gains no consistent benefit from permission to run on four CPUs.

## Reproduce the analysis

Python 3.10 or newer is sufficient; analysis does not require sudo or systemd.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/analyze_a1.py
```

Expected: PASS for 90 trials, 18 conditions, five repeats, and three verified source hashes. Figures use medians and observed minimum–maximum bars, not confidence intervals. The main and pilot sessions remain separate; the analysis uses the fixed original main session only.

## Build, validate, and collect on native WSL/Linux

```bash
bash scripts/build_a1.sh
python3 scripts/selftest_a1.py
python3 scripts/collect_a1.py --pilot
# Review the pilot before running:
python3 scripts/collect_a1.py
```

Use a plugged-in laptop with the Performance plan selected and avoid competing workloads. Collection requires working cgroup v2/systemd CPU controls and sudo. It uses transient services, records actual settings and OS statistics, and saves each new session separately. It does not cap existing applications or change Windows power policy. Physical core/SMT placement is not established by WSL's guest CPU IDs.

The collector calibrates one fixed total iteration count toward two seconds on one guest CPU. It then uses that same work in every condition. Adding threads does not silently increase the workload. Source snapshots, exact commands, recorded executable hash, environment information, predictions, and available power snapshots are saved with the results. The executable bytes are not bundled; its recorded hash cannot be independently verified from an absent executable.

## Files

- `src/a1_bench.cpp`: fixed-work compute benchmark with an affine reference check.
- `scripts/build_a1.sh`, `selftest_a1.py`: build and independently recomputed small checksum checks.
- `scripts/collect_a1.py`, `a1_trial_exec.py`: collection and actual-control/statistics capture.
- `scripts/analyze_a1.py`: coverage/settings/hash/arithmetic checks, CSV and figure generation.
- `data/raw/`: unchanged main and pilot ZIPs; keep them compressed.
- `data/processed/`: trials, grouped summaries, and validation record.
- `plots/`: three figures, each PNG and SVG.
- `RUBRIC-COVERAGE.md`: category weights, evidence, and limits; not a grade estimate.

Do not upload `.venv/`, `bin/`, or cache directories. The package contains no claimed hardware-cycle, CPU-frequency, physical-core, or SMT measurements.

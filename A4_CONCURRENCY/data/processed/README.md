# Derived data and statistical conventions

The final main session is `a4-main-20261211-204108-972541/`. Regenerate it with `python -B scripts/analyze_a4.py` from the project root. The adjacent pilot directory is historical and is never pooled with main trials.

| File | Contents and units |
|---|---|
| `trials.csv` | 825 audited trials. Seconds, attempted Mops/s, ns/attempt, OS accounting, raw trial quantiles in ns, attempts/successes and condition identifiers. `amount` is table rounds or counter increments per worker. |
| `summary.csv` | 165 conditions; median/min/max of five individual trials, plus design/placement fields. |
| `scaling.csv` | Per-repeat table throughput divided by the same strategy/size/workload/distribution's one-worker throughput at the same repeat/seed. |
| `strategy_advantage.csv` | Per-repeat striped/coarse throughput for matching size/workload/distribution/workers and seed. |
| `counter_scaling.csv` | Each counter layout's throughput divided by its own one-worker throughput at the same timing-repeat index. Counters do not have randomized input seeds. |
| `counter_ratios.csv` | Padded/packed and padded/shared throughput ratios at the same worker count and timing-repeat index. |
| `success_rates.csv` | Actual find hit, insert success and erase success fractions; final sizes and successful insertion/erasure Mops/s. Empty fields mean no attempts of that kind, not zero successes per attempt. |
| `coordination_context.csv` | Mean full timed batch in µs, separate empty-gate time in µs, their contextual ratio, and CPU/wall accounting diagnostic. The ratio is not an additive overhead fraction. |
| `amdahl_reference.csv` | Endpoint-matched striped Amdahl reference, effective f and model-compatibility flag. f is not clipped; incompatible models have no predicted speedup. This is contextual, not an independent prediction or a measured serial component. |
| `validation.json` | Fresh raw/source/coverage audit, trace-reconstruction scope, supplemental race-log checks, main ZIP digest, pilot audit and analysis-script digest. |

Throughput is `operations / total_seconds / 1e6`; ns/op is `total_seconds / operations * 1e9`. Table operations count all attempts; counter operations count all increments across workers. Timed table seconds sum fresh-round batch timers; the larger driver wall time includes untimed reset/creation/validation work.

Figure centers are medians and bands are observed minima/maxima. Ratio figures summarize the five paired ratios rather than dividing two medians. Latency figures summarize each trial's nearest-rank sample quantile; they do not pool samples across runs. No outliers, unsuccessful operations or timestamp baselines are subtracted. No min/max band is called a confidence interval.

CPU/wall and context-switch fields are operating-system diagnostics, not hardware counters or physical utilization. Unsupported PMU probe readings are explicitly unavailable, not measured zeros. The raw ZIP holds per-round times, individual operation and baseline samples, calibration choices and exact seeds for deeper inspection.

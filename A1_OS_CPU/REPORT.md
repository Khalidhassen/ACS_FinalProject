# A1: CPU Affinity and Aggregate CPU Quotas

**Khalid Hassen · ECSE 4320/6320 · December 6, 2026**

## Question and hypotheses

I investigated how CPU affinity and cgroup CPU-time quotas affect a compute workload, and how each control changes the effect of the other. I used four independent workers to expose available concurrency, then one worker as a negative control.

Before the main collection, I saved AI-assisted hypotheses in the session's `predictions.txt`: wider affinity may help independent workers when CPU time is available; aggregate quotas should limit their combined CPU time; a wider set may help little under a restrictive quota; and one worker cannot gain four-way execution just by being allowed on four CPUs. These main predictions followed the initial capability test and four-case pilot. They were recorded before the 90 main measurements, not before all project observations.

## Mechanisms and expected failure modes

**CPU affinity** restricts which Linux guest CPUs a process and its inherited threads may use. I varied the allowed set across CPU 0, CPUs 0–1, and CPUs 0–3. Narrow affinity can prevent independent workers from running concurrently; wide affinity cannot create work that the application does not parallelize. These guest sets are not verified physical-core or SMT placements.

**CPU quotas** cap the aggregate execution time of all processes/threads in a cgroup over a replenishment period. I tested 50%, 100%, 200%, and no quota with a 100 ms period. A 100% setting corresponds to one CPU-time equivalent, not 100% of every allowed CPU. Multiple workers can use the budget concurrently and then be throttled until the next period.

The interaction question is whether widening affinity continues to improve throughput when the total CPU budget becomes the limiting resource. A useful approximate capacity model is `min(worker count, allowed guest CPUs, quota/100)` CPU-time equivalents, with no quota term for unlimited cases. This is a scheduling model, not a prediction of fixed iterations/s: frequency, host placement, scheduling overhead, and quota-period boundaries can change measured throughput.

## Environment and method

| Item | Recorded configuration |
|---|---|
| CPU | Intel Core i7-12700H; 20 guest logical CPUs available |
| OS | Ubuntu 22.04.3 LTS in WSL2; kernel 6.18.58.1-microsoft-standard-WSL2 |
| Compiler | GCC/g++ 11.4.0; `-O3 -std=c++17 -pthread -Wall -Wextra -Wpedantic` |
| Controls | cgroup v2 CPU controller, systemd transient services, CPUAffinity and CPUQuota |
| Power | Windows Performance plan recorded before and after the main session |
| Timing | C++ steady_clock elapsed time and CLOCK_PROCESS_CPUTIME_ID |
| Statistics | cgroup cpu.stat; process voluntary/involuntary context switches |
| Repetitions | Five repeats for each of 18 conditions; deterministic shuffled order per repeat |

The main matrix was four workers × affinity widths 1/2/4 × four quota settings, giving 12 conditions. The negative-control matrix used one worker × widths 1/4 × unlimited/100%/200%, giving six more. The 90 main trials are separate from the earlier pilot.

I calibrated a fixed workload once on one guest CPU without a quota, targeting roughly two seconds. The resulting **2,186,110,112 total iterations** was held identical across every main condition. Each worker receives an approximately equal partition, with remainders distributed explicitly. This is a fixed-total-work comparison, not an increasing-work test.

The benchmark uses an unsigned 64-bit linear recurrence with distinct worker seeds and defined modular overflow. Workers warm up and wait at a start barrier. Timing begins just before releasing them and ends after joining them, so it includes scheduling, release, and join overhead. Reference checking is outside the timed region. No shared counter/atomic operation is used in the inner work loop.

Each worker's result is compared against an O(log n) affine-composition reference. A separate Python self-test recomputes small cases using a naive recurrence, including uneven partitions, and checks invalid inputs. The workload measures integer iterations/s, not floating-point performance or hardware cycles. Three archived source hashes match the packaged source files. The recorded executable hash identifies the original build, but its bytes were not uploaded, so that binary hash was not independently recomputed.

## Main results: affinity × quota

Median elapsed times for identical work, across five repeats:

| Aggregate quota | 1 allowed CPU (s) | 2 allowed CPUs (s) | 4 allowed CPUs (s) |
|---|---:|---:|---:|
| unlimited | 2.118 | 1.100 | 0.553 |
| 50 | 4.213 | 4.246 | 4.321 |
| 100 | 2.147 | 2.118 | 2.158 |
| 200 | 2.078 | 1.103 | 1.065 |

![Affinity and quota interaction](plots/affinity_quota.png)

Without a quota, widening the set from one to four guest CPUs reduced median time from 2.118 to 0.553 seconds, a **3.83× speedup**. Throughput increased from 1.032 to 3.954 billion iterations/s. Two allowed CPUs produced 1.988 billion iterations/s. These results show useful concurrent execution under the tested guest scheduling conditions; they do not establish physical-core placement or general linear scaling for other workloads.

At a 100% quota, median time stayed close to 2.1 seconds across all three affinity widths. The four-CPU set delivered 1.013 billion iterations/s versus 1.018 for the one-CPU set. Wider execution permission therefore provided no consistent throughput benefit when the shared CPU-time budget was approximately one CPU.

At 50%, median times were 4.213, 4.246, and 4.321 seconds for widths 1/2/4. Their ranges overlap; I do not claim a statistically established penalty from the small difference. At 200%, widths two and four were much faster than width one, while widening from two to four gave only a modest difference: 1.103 versus 1.065 seconds. The quota prevented four workers from sustaining four CPU-time equivalents.

The mechanisms therefore interact: the effect of affinity depends on whether the CPU-time budget can support additional concurrent execution. Affinity limits where work may run; quota limits how much aggregate execution time it may consume.

## Accounting and throttling evidence

![CPU-time consumption and throttling](plots/accounting.png)

The median timed process-CPU/elapsed-time ratio without a quota was approximately 1.00, 1.99, and 3.97 for affinity widths 1/2/4. With a 50% quota, it stayed near 0.50 across all widths. With four allowed CPUs and a 200% quota, it was approximately 2.06. These are CPU-time consumption ratios, not frequencies, hardware-core counts, or utilization of the entire laptop.

At four allowed CPUs, median periods with throttling were 44 at 50%, 22 at 100%, and 10 at 200%; the unlimited case recorded zero. Conversely, four workers confined to one CPU recorded no median throttling at 100% or 200%, because the affinity bottleneck already restricted aggregate execution. The counters reinforce the resource-budget interpretation rather than merely relying on requested settings.

The cgroup statistics bracket the entire benchmark subprocess, including startup, warmup, and result checking; the C++ timers bracket the narrower work-release/join interval. I do not divide cgroup usage by that narrower time and call it exactly matched accounting. Nor do I add multi-CPU throttled_usec to wall time as if it were one serial delay. Short finite windows can also consume a favorable initial/final quota-period fraction, explaining ratios slightly above the nominal quota; they are retained rather than automatically marked enforcement failures.

## Negative control and AI-resilience checkpoint

Median elapsed times with one worker:

| Quota | 1 allowed CPU (s) | 4 allowed CPUs (s) |
|---|---:|---:|
| unlimited | 2.068 | 2.145 |
| 100 | 2.150 | 2.122 |
| 200 | 2.143 | 2.113 |

![Single-worker negative control](plots/negative_control.png)

One worker received no consistent benefit from allowing four guest CPUs or raising a quota above one CPU-time equivalent. Without a quota, the width-one/four medians were 2.068/2.145 seconds, with overlapping observed ranges. Permission to use more CPUs does not create application-level parallelism. This is an actual measured case in which expanding a resource allowance did not help.

The AI-resilience checkpoint is a plausible flawed benchmark design: applying a 100% quota while expecting each of four threads to get one full CPU, or multiplying the iteration count by the thread count and calling the changed workload a speedup test. I corrected those design assumptions by fixing total work, controlling aggregate quotas, and recording actual affinity/cpu.max and parent limits. I do not claim that an unimplemented flawed version was experimentally measured.

## Validation, scope, and limitations

The analysis verifies exact coverage of 90 trials, five repeats per condition, identical total work, PASS status, checksum consistency within thread count, actual affinity sets, quota values, no recorded parent quota cap, endpoint CPUs within the allowed sets, three source hashes, arithmetic, and both Performance snapshots. All checks passed. Checksums differ between one and four workers because their seeds and partitions differ; consistency is checked within each worker-count family. The pilot used a separately calibrated work count and is not pooled with the main session.

WSL virtualizes CPU placement. The guest's topology display is not proof of which physical P/E cores or SMT siblings executed the work, and the Windows host remained free to schedule other activity. Performance mode is a policy record, not a fixed-frequency lock. Temperature, hardware frequency, PMU cycles, energy, and host-wide isolation were not measured. Worker start/end CPU snapshots also do not count all migrations between those endpoints. The project uses the OS statistics actually available for these mechanisms.

This is one integer-compute workload, so results should not be generalized to memory bandwidth, latency-sensitive services, or I/O. Five repeats provide descriptive variability, not confidence intervals or significance tests. Thread creation is outside timing, but barrier release, scheduling, and joins are included. Small timing differences should be interpreted alongside the recorded ranges.

The raw main and pilot ZIPs, source snapshots, exact commands, environment records, hypotheses, and power snapshots are preserved. `python scripts/analyze_a1.py` rebuilds parsed tables and all three figure pairs from the original main session. New collections are saved separately and are not silently added to the analysis.

## Rubric and AI-use summary

The project covers two mechanisms, their factorial interaction, a measured failure/negative case, correctness checks, OS accounting evidence, repeated controlled measurements, and reproducible analysis. The detailed 100-point rubric mapping is in [RUBRIC-COVERAGE.md](RUBRIC-COVERAGE.md); it describes evidence, not a predicted grade.

I ran the experiments on my laptop and supplied the original output. ChatGPT/Codex generated most implementation, collection, checking, analysis, and draft prose. I do not claim independently authored validators. See [AI-USE.md](AI-USE.md).

## References

- Linux kernel documentation: [Control Group v2](https://docs.kernel.org/admin-guide/cgroup-v2.html), CPU bandwidth controls and accounting.
- systemd: [Resource control](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html), CPUQuota and CPUQuotaPeriodSec.
- systemd: [Execution settings](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html), CPUAffinity.
- Course handout: ECSE4320_6320_TrackA_Projects.pdf, Project A1 and common requirements.
